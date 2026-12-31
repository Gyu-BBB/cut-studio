"""Checks an imported marker list the way a save would, without saving anything.

The browser can check plain markers itself.  Fields that other features add to a
marker are known only to their own normalisers, so a file that carries them is
accepted only when a save would keep every value.
"""

LIMIT=2*1024*1024
ERROR='마커 파일에 이 프로젝트에 저장할 수 없는 정보가 있어요.'


def check(request):
    project=request.json(LIMIT,keys=('project',))['project']
    if request.app.validate(project)['markers']!=project.get('markers'):
        raise ValueError(ERROR)
    return {'ok':True}


def register(registry):
    registry.post('marker-check',check)
