"""PRJ-06 native v1 legacy text-only snapshot migration diagnostic."""
import project_migration
from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore

TOP={'version','id','name','width','height','fps','tracks','assets','clips'}
TRACK={'id','name','type','muted','locked','syncRipple'}
CLIP={'id','trackId','kind','text','fontSize','color','start','duration','sourceIn',
      'x','y','scale','opacity','rotation','volume','brightness','cropLeft','cropRight','cropTop','cropBottom',
      'maskShape','maskX','maskY','maskWidth','maskHeight','contrast','saturation',
      'fadeIn','fadeOut','audioFadeIn','audioFadeOut','endX','endY'}


def _plain_shape(document):
    """Only earlier native 0.2-style asset-free titles. No media/LUT/plug-in lookup."""
    if document.keys()!=TOP or document.get('assets')!=[]:
        raise ReadFault('MIGRATION_LEGACY_TITLE_SCOPE_REQUIRED')
    if (not isinstance(document['tracks'],list) or not 1<=len(document['tracks'])<=4 or
        not isinstance(document['clips'],list) or not 1<=len(document['clips'])<=8):
        raise ReadFault('MIGRATION_LEGACY_TITLE_SCOPE_REQUIRED')
    for item,allowed in ((document,TOP),*((row,TRACK) for row in document['tracks']),*((row,CLIP) for row in document['clips'])):
        if (type(item) is not dict or not item.keys()<=allowed or
            any(type(v) not in (str,int,float,bool,type(None)) for key,v in item.items()
                if key not in ('tracks','assets','clips'))):
            raise ReadFault('MIGRATION_LEGACY_TITLE_SCOPE_REQUIRED')
    if any(x.get('type')!='visual' for x in document['tracks']) or any(
            x.get('kind')!='text' or x.get('maskShape','none')!='none' for x in document['clips']):
        raise ReadFault('MIGRATION_LEGACY_TITLE_SCOPE_REQUIRED')


def _summary(report):
    issues=report['issues']
    return {'kind':'cut-studio-native-migration-summary','version':1,
            'sourceFormat':report['sourceVersion'],'targetFormat':1,'canCopy':report['canCopy'],
            'authoredComparison':report['comparison'],
            'counts':{'missingSources':len(report['missing']),'reportedBlockingIssues':len(issues),
                      'omittedFields':sum(i.get('kind')=='field' and i.get('reason')=='omitted' for i in issues),
                      'changedFields':sum(i.get('kind')=='field' and i.get('reason')=='changed' for i in issues),
                      'otherIssues':sum(i.get('kind')!='field' for i in issues)},
            'addedDefaults':[k for k in ('markers','exportRange') if k in report['addedDefaults']]}


def inspect(raw):
    try:
        document=project_migration.parse(raw)
        if type(document.get('version')) is not int or document['version']!=1:
            # Native review rejects unsupported schema before inspector/validator.
            def reject(_):raise ReadFault('MIGRATION_FORMAT_UNSUPPORTED')
            report,_=project_migration.review(raw,reject,reject)
        else:
            _plain_shape(document)
            # Fixed built-in font inventory is OS-owned and path-independent of
            # document fields. No media registry, effects, or arbitrary font paths.
            # The native validate() is used with isolated empty media inventory.
            import server
            report,_=project_migration.review(raw,server.inspect_project,lambda d:server.validate(d,isolated_assets={}))
        return _summary(report)
    except ReadFault:raise
    except (ValueError,KeyError,TypeError,RecursionError,OSError,OverflowError):
        raise ReadFault('MIGRATION_LEGACY_TITLE_INVALID_OR_UNAVAILABLE') from None


class ApprovedProjectMigrationStore(ApprovedStagedReadStore):
    prefix='PROJECT_MIGRATION'
    suffix='.cutstudio.json'
    max_bytes=16*1024

    def get_approved_project_migration_summary(self,approval_id):
        return inspect(self._approved_bytes(approval_id))
