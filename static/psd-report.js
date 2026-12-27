(() => {
  'use strict';
  const words={
    ko:{title:'PSD·PSB 가져오기 검사', document:'문서', count:'레이어 {0}개',recordCount:'원본 레이어 레코드 {0}개 (편집 가능한 레이어 수 아님)',unknown:'레이어 수 확인 불가',
      structural:'확인한 구조 (원본에서 발견, 편집 가져오기 미지원)', structure_partial:'일부 구조만 확인했어요. 목록에 없는 구조도 들어 있을 수 있어요.',
      structure_unread:'이 형식·정밀도에서는 레이어 구조별 개수를 확인하지 않았어요.',structure_zero:'확인한 레이어 기록에서 문자·스마트 오브젝트·래스터/벡터 마스크 표시는 찾지 못했어요.',
      structure_text:'문자 레이어',structure_smartObject:'스마트 오브젝트 레이어',structure_rasterMask:'래스터 마스크 레이어',structure_vectorMask:'벡터 마스크 레이어',
      layer:'레이어 {0}',blocked:'편집 가능한 레이어로 가져오지 않았어요. 프로젝트는 바뀌지 않았습니다.',
      loss:'계속하면 아래 정보는 가려지거나 변환됩니다. 원본 PSD는 그대로입니다.',
      flat:'합성 이미지로 가져오면 각 레이어·편집 효과·스마트 오브젝트가 별도로 남지 않습니다.',
      possible:'PSD에 저장된 합성 이미지가 있으면 한 장의 PNG로 가져올 수 있어요.',
      cancel:'취소',ok:'손실을 확인하고 레이어 가져오기',composite:'합성 이미지로 가져오기',close:'닫기',omitted:'그 외 {0}개',
      header_only:'파일 헤더만 읽었습니다. 본문·원본 레이어·합성 이미지는 읽거나 업로드하지 않았어요.',
      psb_upload_size:'파일 크기가 PSB 업로드 한도인 96 MiB를 넘어요.',
      psb_memory:'픽셀만 RGBA로 펼치면 약 {0} MiB입니다. 실제 메모리 사용은 더 많을 수 있어요.',
      psb:'PSB에 포함된 한 장의 합성 이미지로 가져올 수 있어요.',psb_layers:'PSB의 원본 레이어·편집 효과는 가져오지 않아요.',psb_size:'PSB는 96 MiB, 변 길이 8192픽셀, 총 1800만 픽셀까지 지원해요.',psb_rgb:'PSB는 추가 채널 없는 RGB 8비트 합성만 지원해요.',psb_row:'PSB의 압축 행 길이 또는 픽셀 데이터가 올바르지 않아요.',psb_compression:'PSB의 비압축 또는 PackBits RLE 합성만 지원해요.',invalid_header:'PSD 헤더가 손상됐거나 지원 범위를 넘어요.',
      precision_loss:'현재 합성 가져오기와 PSD 출력은 채널당 8비트입니다. 이 PSD의 16/32비트 색 값과 밝기 범위를 유지할 수 없어 가져오지 않았어요.',
      precision_intro:'자동으로 8비트로 변환하지 않아요. 원본과 프로젝트는 바뀌지 않았습니다.',
      channel_count:'채널 {0}개',icc_depth:'원본 ICC 정보만 읽었습니다. 프로필을 적용하거나 변환하지 않았어요.',
      color_mode:'RGB가 아닌 색상 모드는 편집 가능한 레이어로 보존되지 않아요.',depth:'8비트 이외의 색 심도는 보존되지 않아요.',
      extra_channels:'추가 문서 채널은 개별 편집 채널로 가져오지 않아요.',icc:'이 ICC 프로필이나 색상 정책은 유지하지 않아요. 가져온 색이 달라질 수 있어요.',icc_srgb:'이 Mac의 sRGB와 동일한 프로필을 PNG에도 유지해요.',icc_unverified:'확인하지 못한 ICC',icc_invalid:'손상되었거나 읽을 수 없는 ICC',icc_ambiguous:'중복 ICC',icc_untagged:'프로필을 적용하지 않도록 지정된 원본',
      no_layers:'분리 가능한 픽셀 레이어가 없어요.',no_composite:'포함된 합성 이미지가 없어요. Photoshop에서 호환성을 최대로 저장해 다시 시도하세요.',capacity:'레이어 수나 픽셀 크기가 현재 프로젝트의 한도를 넘어요.',
      text:'Photoshop 문자 레이어',group:'레이어 그룹',layer_style:'레이어 스타일',smart_object:'스마트 오브젝트',
      styled_title_block:'명시된 한 개의 단순 문자 스타일만 지원합니다. 지원하지 않는 글꼴·레이아웃·효과는 가져오지 않아요.',
      styled_title_ready:'파일에 선언된 글자/스타일을 편집 가능한 제목으로 복사합니다. 원본 래스터를 표시하고 새 제목은 숨김으로 유지해요. 기록된 문자와 원본 화면의 실제 글자 일치는 검증하지 않습니다. Photoshop의 글꼴·배치·렌더와 다를 수 있습니다.',
      visible_title_block:'보이는 글자가 정확히 확인되는 단순 실험용 문자 파일만 지원합니다. 다른 문자 구조는 가져오지 않았어요.',
      visible_title_ready:'원본 래스터는 표시 상태로 유지하고 새 편집 제목은 숨김으로 추가합니다. 원본 글꼴·스타일·배치는 보존하지 않습니다.',
      vector_rectangle_block:'숨겨진 픽셀이 없고 합성과 일치하는 단순 벡터 사각형 PSD만 지원해요. 복합 마스크 및 효과는 지원하지 않아요.',
      vector_rectangle_ready:'사각형을 편집 가능한 네이티브 마스크로 가져옵니다. 사각형 밖의 RGB와 알파는 원본에서 이미 0이고, 숨겨진 내용을 복원하지 않아요.',
      vector_rectangle_pair_ready:'단색 래스터 배경과 사각형을 별도 트랙에 가져옵니다. 위 사각형만 편집 가능한 마스크를 유지하며, 숨겨진 내용을 복원하지 않아요.',
      vector_rectangle_raster_base_ready:'보이는 부분에 다양한 픽셀이 있는 불투명 래스터 배경과 사각형을 별도 트랙에 가져옵니다. 가려진 영역과 인접 경계는 동일한 단색인 경우만 지원해요.',
      smart_raster_block:'원본 PNG와 레이어 픽셀이 일치하는 단순 내장 스마트 오브젝트만 가져올 수 있어요. 외부 링크와 변형은 지원하지 않아요.',
      smart_raster_confirm:'원본 PNG를 바이트 그대로 보존하고 교체·복귀할 수 있는 이미지 클립으로 넣어요. Photoshop 효과와 오브젝트 구조는 옮기지 않아요.',
      folder_unsupported:'같은 크기의 캔버스에서 한 단계 통과 혼합 폴더와 일반 픽셀 레이어만 지원해요.',
      invert_editable:'원본 레이어와 색 반전·포스터화 조정을 각각 편집할 수 있어요.',
      invert_unsupported:'일치하는 합성 이미지가 있는 불투명 RGB8 픽셀 레이어 하나와 마스크 없는 색 반전 또는 포스터화 조정 하나만 지원해요.',
      folder_keep_hierarchy:'픽셀 레이어와 순서뿐 아니라 한 단계 폴더 이름과 소속도 유지해요. 문서 설정은 유지하지 않아요.',
      psb_positioned_mask_ready:'PSB 위치 지정 마스크와 원본 알파·불투명도를 별도로 보존합니다.',
      psb_positioned_mask_block:'지원하지 않는 위치 지정 PSB 마스크입니다.',
      positioned_mask_ready:'원본 마스크 영역, 바깥쪽 기본값, 이미지 알파와 불투명도를 별도로 보존합니다.',
      positioned_mask_block:'정확한 위치 지정 일반 PSD 래스터 마스크만 지원합니다.',
      smart_exact_ready:'외부 링크 없이 정확한 내장 PNG 원본과 스마트 객체를 가져옵니다.',
      smart_exact_block:'정확한 불투명 또는 투명도 0/255인 내장 sRGB PNG 원본만 지원합니다. 완전 투명 픽셀의 RGB는 0이어야 합니다.',
      psb_ordinary_exact_ready:'외부 호환 미검증 실험적 위→아래 순서 PSB v2의 표시 RGB8 원본 레이어 영역·픽셀·불투명도 및 합성을 유지합니다. RAW/RLE/ZIP 또는 예측 압축은 RAW로 다시 저장합니다.',
      psb_ordinary_bottom_first_ready:'외부 호환 미검증 아래→위 순서 PSB v2의 원본 픽셀·영역·불투명도 및 합성을 유지하며 RAW로 다시 저장합니다.',
      psb_ordinary_bottom_first_block:'정확한 합성의 아래→위 순서 일반 RGB8 PSB 레이어 3~5개만 지원합니다.',
      psb_ordinary_exact_block:'정확한 합성이 있는 일반 표시 RGB8 PSB 레이어 3~5개만 지원합니다.',
      ordinary_exact_ready:'RAW/RLE/ZIP 원본 레이어 영역과 픽셀, 불투명도, 순서를 별도로 유지합니다.',
      ordinary_hidden_exact_ready:'숨은 레이어 1개의 원본 픽셀도 보관합니다. 화면에는 숨김 상태를 유지하지만 나중에 표시할 수 있습니다.',
      ordinary_exact_block:'정확한 합성 이미지가 있는 일반 RGB8 레이어 3~5개만 지원합니다.',
      nested_folder_ready:'원본 픽셀·레이어 불투명도·최대 두 단계 폴더를 그대로 가져옵니다.',
      nested_hidden_exact_ready:'숨은 자식 원본 픽셀도 포함되며 숨김 상태와 폴더가 유지됩니다. 가림 처리된 공유용 사본이 아닙니다.',
      nested_standard_order_ready:'표준 위-아래 PSD 기록 순서를 해석해 원본 픽셀과 최대 두 단계 폴더를 보존합니다.',
      nested_folder_block:'불투명한 기본 레이어와 최대 두 단계 통과 혼합 폴더, 정상 픽셀 합성만 지원합니다.',
      normal_matte_ready:'두 원본 레이어, 부분 알파 매트, 불투명도를 별도로 가져옵니다.',
      normal_matte_block:'불투명한 전체 레이어 두 장과 부분 매트, 위 레이어의 부분 불투명도만 지원합니다.',
      masked_blend_block:'불투명 기본 레이어와 전체 래스터 마스크가 있는 곱하기/스크린 레이어 하나만 지원해요.',
      masked_blend_ready:'레이어 두 장과 알파 매트를 별도로 가져와요. 혼합 모드와 레이어 불투명도도 유지합니다.',
      psb_editable_block:'내장 합성과 일치하는 기본 RGB8 레이어 최대 세 장(정확한 720p 잘린 레이어 포함), 같은 Full HD·QHD 캔버스에서는 잘린 레이어 포함 최대 여덟 장을 지원해요.',
      psb_editable_memory:'편집 가능한 레이어의 픽셀 예산을 초과했어요. 합성 이미지로 가져오는 방법을 확인하세요.',
      psb_editable_estimate:'레이어·합성 픽셀 추정 {0} MiB / 작업 한도 {1} MiB (실제 메모리와 다를 수 있음).',
      psb_editable_sparse:'같은 크기의 캔버스에 상단 레이어의 실제 픽셀 사각형만 넣어요. 위치와 불투명도를 유지합니다. 변형이나 효과를 추가하지 않은 경우 같은 위치로 내보낼 수 있어요.',
      psb_editable_confirm:'픽셀 레이어와 위치·불투명도를 각각 가져와 빈 캔버스에 같은 비율로 맞춰요. 문서 설정·잠금은 유지하지 않아요.',
      blend_pair_unsupported:'같은 크기의 캔버스에서 네이티브 sRGB 곱하기·스크린 또는 정확한 불투명 오버레이 쌍만 가져올 수 있어요.',
      blend_pair_overlay_ready:'두 불투명 전체 캔버스 원본과 위 오버레이 혼합을 정확히 보존해요. 합성 RGB가 일치하는 파일만 가져옵니다.',
      blend_pair_ready:'두 픽셀 레이어와 위 레이어의 혼합 모드를 보존해요.',
      blend_pair_intro:'레이어를 합치지 않고 가져옵니다. 원본 PSD는 그대로입니다.',
      rgb16_copy_block:'같은 크기의 빈 캔버스에서 Mac sRGB 또는 Display P3 프로필이 내장된 기본 RGB 16비트 PSD 픽셀 레이어만 지원해요.',
      icc_p3_to_srgb:'Display P3 → sRGB',
      rgb16_p3_notice:'Display P3 색상을 ColorSync로 sRGB로 변환합니다. sRGB로 표현할 수 없는 색은 잘립니다. 투명도는 별도로 반올림합니다.',
      rgb16_blend_notice:'sRGB 곱하기 혼합을 레이어에 유지해요. 미리보기는 8비트이고, 편집 레이어 16비트 PSD로 저장할 때 원본 16비트 픽셀을 사용해요.',
      rgb16_copy_notice:'각 레이어의 RGB와 투명도를 8비트로 반올림합니다. 편집본은 8비트이며 원본 파일은 그대로예요. 이 맥에 보관하는 원본 사본은 레이어를 편집하지 않았을 때 다시 받을 수 있어요.',
      raster_matte:'레이어 본체와 알파 매트를 따로 가져와요.',positioned_raster_matte:'마스크 위치와 바깥 영역의 기본값을 전체 크기 알파 매트에 옮겨요. 원래 PSD 마스크 사각형은 별도로 보존하지 않아요.',one_simple_mask:'전체 크기 이미지에 붙은 단순 래스터 마스크 하나만 지원해요.',
      mask_canvas:'PSD와 프로젝트의 크기가 같아야 해요.',mask_color:'이 ICC 프로파일은 편집할 수 있는 마스크 가져오기에서 지원하지 않아요.',
      layer_mask:'레이어 마스크',vector:'벡터 레이어 또는 획',adjustment:'조정 레이어 또는 채우기',
      unknown_tag:'지원하지 않는 Photoshop 레이어 속성',pixel_geometry:'비어 있거나 크기 제한을 넘는 픽셀 레이어',
      channels:'지원하지 않는 레이어 채널',blend_mode:'일반 이외의 혼합 모드',clipping:'클리핑 레이어',
      non_pixel:'편집 가능한 픽셀 레이어가 아닌 구조',blend_ranges:'사용자 지정 혼합 범위',
      off_canvas:'캔버스 바깥의 픽셀은 잘려요.',locks:'Photoshop 레이어 잠금은 유지하지 않아요.',
      layer_name:'긴 레이어 이름은 잘려요.',global_mask:'문서 전체 마스크',alternate_layers:'지원하지 않는 대체 레이어 데이터',
      document_metadata:'문서 설정·레이어 컴프 같은 편집 메타데이터는 유지하지 않아요.',
      structure:'PSD 구조를 끝까지 확인하지 못했어요.',raster_data:'픽셀 데이터를 읽지 못했어요.'
    },
    en:{title:'PSD/PSB import report',document:'Document',count:'{0} layers',recordCount:'{0} source layer records (not the editable layer count)',unknown:'Layer count unavailable',
      structural:'Structures detected in source (not editable imports)',structure_partial:'Only part of the structure was checked. Unlisted structures may still exist.',
      structure_unread:'Layer structure counts were not inspected for this format or precision.',structure_zero:'No recognized markers for these layer types appeared in the scanned records.',
      structure_text:'Text layers',structure_smartObject:'Smart object layers',structure_rasterMask:'Layers with raster masks',structure_vectorMask:'Layers with vector masks',
      layer:'Layer {0}',blocked:'No editable layers were imported. The project is unchanged.',
      loss:'Continuing will omit or convert the information listed below. Your original PSD stays untouched.',
      flat:'A composite is a single image. Individual layers, editable effects, and smart objects are not retained.',
      possible:'Try importing the saved composite as one PNG, if present.',
      cancel:'Cancel',ok:'Accept loss and import layers',composite:'Import as composite',close:'Close',omitted:'{0} more',
      header_only:'Only the file header was read. The body, source layers and composite were not read or uploaded.',
      psb_upload_size:'The file exceeds the 96 MiB PSB upload limit.',
      psb_memory:'Its pixels alone would use about {0} MiB in RGBA. Actual memory use may be higher.',
      psb:'This PSB can be imported as its embedded composite image.',psb_layers:'The PSB source layers and editable effects are not imported.',psb_size:'PSB imports are limited to 96 MiB, 8192 pixels per side and 18 megapixels.',psb_rgb:'Only an 8-bit RGB PSB composite without extra channels is supported.',psb_row:'The PSB packed row sizes or pixels are not valid.',psb_compression:'Only uncompressed or PackBits RLE PSB composites are supported.',invalid_header:'Invalid PSD header or dimensions outside the import limit.',
      precision_loss:'The current composite import and PSD export use 8 bits per channel. Import was blocked because the original 16/32-bit color values and range cannot be preserved.',
      precision_intro:'No automatic 8-bit conversion was performed. The source and project are unchanged.',
      channel_count:'{0} channels',icc_depth:'Source ICC metadata read only. No profile was applied or converted.',
      color_mode:'Non-RGB color mode cannot be preserved in editable layers.',depth:'Bit depths other than 8 bits per channel are not preserved.',
      extra_channels:'Additional document channels are not retained as separate editable channels.',icc:'This ICC profile or color policy is not retained. Imported colors may look different.',icc_srgb:'The embedded profile matches the local Mac sRGB profile and is carried into the PNG.',icc_unverified:'Unverified ICC',icc_invalid:'Invalid or unreadable ICC',icc_ambiguous:'Duplicate ICC profiles',icc_untagged:'Source intentionally untagged',
      no_layers:'No separable pixel layers were found.',no_composite:'No embedded composite was found. Save with Maximize Compatibility in Photoshop and try again.',capacity:'Layer count or pixel dimensions exceed the project limit.',
      text:'Photoshop text layer',group:'Layer group',layer_style:'Layer style',smart_object:'Smart object',
      styled_title_block:'Only one explicitly declared simple text style is supported. Unrecognized font, layout or effects are refused.',
      styled_title_ready:'Copy the declared text and style into an editable native title. Keep the source raster visible and the native title hidden. The declared literal is not verified against the visible glyphs. Photoshop font rendering and layout may differ.',
      visible_title_block:'Only the verified visible synthetic text profile is supported. Other text structures are not imported.',
      visible_title_ready:'Keep the source raster visible and add a hidden editable title copy. Original typography, styles and layout are not carried over.',
      vector_rectangle_block:'Requires a simple vector rectangle with no concealed pixels and matching composite. Mixed masks and effects are unsupported.',
      vector_rectangle_ready:'Import the rectangle as an editable native mask. RGB and alpha already equal zero outside it; no concealed content is restored.',
      vector_rectangle_pair_ready:'Import a solid raster background and rectangle on separate tracks. The upper rectangle retains its editable native mask; no concealed content is restored.',
      vector_rectangle_raster_base_ready:'Import an opaque raster background with varying visible pixels and a rectangle on separate tracks. The covered area and its adjacent perimeter must be the same flat RGB color.',
      smart_raster_block:'Requires a simple embedded PNG whose pixels match the cached raster. External links and transforms are unsupported.',
      smart_raster_confirm:'Keeps the exact original PNG and creates a replaceable image clip with restore-original support. Photoshop effects and object structure are not imported.',
      folder_unsupported:'Requires one-level visible Pass Through folders, ordinary pixel layers and matching canvas size.',
      invert_editable:'The original raster and the Invert or Posterize adjustment will remain independently editable.',
      invert_unsupported:'Requires one opaque RGB8 raster, one unmasked Invert or Posterize adjustment, and a matching stored composite.',
      folder_keep_hierarchy:'Raster order and one-level folder names and membership are retained. Other document settings are not retained.',
      psb_positioned_mask_ready:'Preserve PSB positioned mask, source alpha and opacity separately.',
      psb_positioned_mask_block:'Unsupported positioned PSB bitmap mask.',
      positioned_mask_ready:'Preserve authored mask rectangle, outside default, image alpha and opacity.',
      positioned_mask_block:'Requires an exact ordinary positioned PSD bitmap mask.',
      smart_exact_ready:'Preserve the exact embedded local PNG as a linked smart source.',
      smart_exact_block:'Requires an exact opaque or binary-alpha embedded sRGB PNG source without external links or hidden RGB.',
      psb_ordinary_exact_ready:'Preserve visible experimental top-down PSB v2 (not externally verified) RGB8 source bounds, pixels, opacity and composite. RAW/RLE/ZIP or prediction input re-exports as RAW.',
      psb_ordinary_bottom_first_ready:'Preserve source pixels, bounds, opacity and composite of explicitly bottom-first PSB v2; re-export as RAW. External compatibility is not verified.',
      psb_ordinary_bottom_first_block:'Requires three to five visible bottom-first RGB8 PSB layers and an exact composite.',
      psb_ordinary_exact_block:'Requires three to five ordinary visible RGB8 PSB layers and an exact composite.',
      ordinary_exact_ready:'Keep the original RAW/RLE/ZIP source rectangles, raster pixels, opacity and order.',
      ordinary_hidden_exact_ready:'Retains one recoverable hidden source raster. It stays hidden on the canvas but can be shown later.',
      ordinary_exact_block:'Requires three to five ordinary RGB8 raster layers and an exact composite.',
      nested_folder_ready:'Preserve original pixels, layer opacity and up to two levels of folders.',
      nested_hidden_exact_ready:'Retains recoverable hidden child source pixels, hidden state and folders. Not a redacted sharing copy.',
      nested_standard_order_ready:'Interpret standard top-down PSD record order; preserve original pixels and up to two levels of folders.',
      nested_folder_block:'Requires an opaque base, up to two Pass Through levels and exact raster composite.',
      normal_matte_ready:'Preserve both opaque raster sources, a partial alpha matte and the independent upper opacity.',
      normal_matte_block:'Requires two opaque full-canvas layers, fractional upper opacity and an everywhere-partial matte.',
      masked_blend_block:'Requires one opaque base and one Multiply/Screen raster layer with a full-canvas mask.',
      masked_blend_ready:'Preserve two editable raster layers and a separate alpha matte, with blend and opacity kept independently.',
      psb_editable_block:'Requires matching basic RGB8 pixels: up to three dense or exact cropped 720p layers, or eight cropped Full HD or QHD layers on matching canvases.',
      psb_editable_memory:'Editable layer raster budget exceeded. Consider importing the composite image.',
      psb_editable_estimate:'Estimated layer and composite pixels: {0} MiB / {1} MiB budget (not process memory).',
      psb_editable_sparse:'Store only the upper layer pixel rectangles on this matching canvas. Placement and opacity are preserved; unmodified placements can be exported as PSB.',
      psb_editable_confirm:'Pixel layers keep their placement and opacity and fit together on the empty canvas. Document settings and locks are not retained.',
      blend_pair_unsupported:'Only a native sRGB Multiply/Screen or exact opaque Overlay pair on a matching canvas can be imported.',
      blend_pair_overlay_ready:'Preserves both opaque full-canvas sources and the upper Overlay blend, only when the merged RGB matches exactly.',
      blend_pair_ready:'Both raster layers and the upper blend mode will be preserved.',
      blend_pair_intro:'Import as separate layers. The original PSD is unchanged.',
      rgb16_copy_block:'Requires same canvas size and basic RGB16 PSD raster layers with the embedded trusted Mac sRGB or Display P3 profile.',
      icc_p3_to_srgb:'Display P3 → sRGB',
      rgb16_p3_notice:'ColorSync converts Display P3 color to sRGB. Out-of-gamut values are clipped. Alpha is rounded separately.',
      rgb16_blend_notice:'The sRGB Multiply mode is editable. The preview is 8-bit; editable RGB16 PSD export uses the original 16-bit pixels.',
      rgb16_copy_notice:'Each layer’s RGB and alpha samples are rounded to 8 bits. The editable layers are 8-bit. The original is unchanged, and an exact local copy can be downloaded while the imported stack is unedited.',
      raster_matte:'Import the layer and alpha matte separately.',positioned_raster_matte:'Mask placement and outside coverage are mapped into a full-canvas alpha matte. The original rectangle is not retained as PSD metadata.',one_simple_mask:'One simple raster mask on a full-canvas image is required.',
      mask_canvas:'PSD and project dimensions must match.',mask_color:'This ICC profile is not supported for editable masks.',
      layer_mask:'Layer mask',vector:'Vector layer or stroke',adjustment:'Adjustment or fill layer',
      unknown_tag:'Unsupported Photoshop layer property',pixel_geometry:'Empty or oversized pixel layer',
      channels:'Unsupported layer channels',blend_mode:'Non-Normal blend mode',clipping:'Clipping layer',
      non_pixel:'Non-pixel layer structure',blend_ranges:'Custom blending ranges',
      off_canvas:'Pixels outside the document canvas are cropped.',locks:'Photoshop layer locks are not retained.',
      layer_name:'A long layer name is shortened.',global_mask:'Document-wide mask',alternate_layers:'Unsupported alternate layer data',
      document_metadata:'Document settings and layer comps are not retained as editable metadata.',
      structure:'The PSD structure could not be fully checked.',raster_data:'The raster channel data could not be read.'
    }
  };
  const tr=()=>words[document.documentElement.lang==='en'?'en':'ko'];
  const el=(tag,text)=>{const n=document.createElement(tag);if(text)n.textContent=text;return n;};
  const blocked=report=>report.omittedBlocker||report.issues.some(i=>i.level==='block');
  function structurePanel(inventory,t){
    const panel=el('section');panel.className='psd-structure-inventory';
    const heading=el('strong',t.structural);panel.append(heading);
    if(inventory.scope==='not_scanned'){
      panel.append(el('p',t.structure_unread));
      return panel;
    }
    const list=el('ul');
    for(const key of ['text','smartObject','rasterMask','vectorMask']){
      const count=inventory.counts?.[key];
      if(Number.isInteger(count)&&count>0){
        const item=el('li',t['structure_'+key]+': '+count);
        item.dataset.psdStructure=key;list.append(item);
      }
    }
    if(list.childElementCount)panel.append(list);
    if(inventory.scope==='partial')panel.append(el('p',t.structure_partial));
    else if(!list.childElementCount)panel.append(el('p',t.structure_zero));
    return panel;
  }
  function validStyledTitle(v){
    return v!==null&&typeof v==="object"&&!Array.isArray(v)&&
      Object.keys(v).sort().join(",")==="color,fontFamily,fontSize,text,textAlign,x,y"&&
      typeof v.text==="string"&&/^[A-Za-z0-9][A-Za-z0-9 .!?:,-]{0,47}$/.test(v.text)&&v.text.trim()===v.text&&
      v.fontFamily==="Arial"&&Number.isInteger(v.fontSize)&&v.fontSize>=24&&v.fontSize<=96&&
      typeof v.color==='string'&&/^#[0-9a-f]{6}$/.test(v.color)&&["left","right","center"].includes(v.textAlign)&&[v.x,v.y].every(n=>typeof n==="number"&&Number.isFinite(n)&&n>=0&&n<=1);
  }
  function validStyledPreview(report){
    return validStyledTitle(report.styledTitleCandidate)&&typeof report.titlePreview==="string"&&
      /^[A-Za-z0-9+/=]+$/.test(report.titlePreview)&&report.titlePreview.length<65536;
  }
  function dialog(report, mode){
    return new Promise(resolve=>{
      const d=el('dialog');d.className='psd-import-report';
      const t=tr(), title=el('h2',t.title);title.id='psd-report-title';
      d.setAttribute('aria-labelledby',title.id);
      const issue=blocked(report)||(mode==='styled-title-copy'&&!validStyledPreview(report));
      const doc=[report.mode,report.depth?report.depth+'-bit':null,report.width&&report.height?report.width+' × '+report.height:null,
        Number.isInteger(report.depthChannels)?t.channel_count.replace('{0}',report.depthChannels):null].filter(Boolean).join(' · ');
      const count=Number.isInteger(report.layerRecords)?t.recordCount.replace('{0}',report.layerRecords):
        Number.isInteger(report.layerCount)?t.count.replace('{0}',report.layerCount):t.unknown;
      const stats=el('p',(doc?t.document+': '+doc+' · ':'')+count);
      const intro=el('p',report.headerOnly?t.header_only:report.compositeDepthBlocked?t.precision_intro:mode==='composite'?t.flat:issue?t.blocked:mode==='blend-pair'?t.blend_pair_intro:t.loss);
      const profile=report.iccProfile;
      const color=profile?el('p',['ICC: '+(profile.state==='srgb'?'sRGB':(t['icc_'+profile.state]||t.icc_unverified)),
        profile.version?'v'+profile.version:null,profile.space].filter(Boolean).join(' · ')):null;
      const list=el('ul');
      for(const item of report.issues){
        if(mode==='composite'&&item.code==='no_layers')continue;
        const n=item.index?(item.name||t.layer.replace('{0}',item.index))+': ':'';
        const row=el('li',n+(t[item.code]||t.unknown_tag)+(item.tag?' ('+item.tag+')':''));
        row.className=item.level==='block'?'psd-blocker':'psd-notice';list.append(row);
      }
      if(report.omitted)list.append(el('li',t.omitted.replace('{0}',report.omitted)));
      const controls=el('div');controls.className='psd-report-actions';
      const masked=mode==='masked-layers'||mode==='masked-blend'||mode==='normal-matte'||(mode==='positioned-mask'||mode==='psb-positioned-mask'),blend=mode==='blend-pair',folder=mode==='folder-children'||mode==='nested-folders'||mode==='psb-nested-folders'||mode==='ordinary-exact',psbLayers=mode==='psb-layers';
      const choices=['ordinary-exact','psb-ordinary-exact','psb-ordinary-bottom-first'].includes(mode)?(!issue?[[mode,document.documentElement.lang==='en'?'Import exact raster layers':'정밀 픽셀 레이어 가져오기']]:[]):mode==='styled-title-copy'?(!issue?[[mode,document.documentElement.lang==='en'?'Copy declared title (keep source)':'선언된 제목 복사 (원본 유지)']]:[]):mode==='visible-title-copy'?(!issue?[[mode,document.documentElement.lang==='en'?'Create editable title copy':'편집 제목 사본 만들기']]:[]):mode==='vector-rectangle'?(!issue?[[mode,document.documentElement.lang==='en'?'Import editable rectangle':'편집 가능한 사각형 가져오기']]:[]):['smart-raster','smart-exact'].includes(mode)?(!issue?[[mode,document.documentElement.lang==='en'?'Import embedded PNG clip':'내장 PNG 클립 가져오기']]:[]):mode==='invert-adjustment'?(!issue?[[mode,document.documentElement.lang==='en'?'Import original and adjustment':'원본과 조정 레이어 가져오기']]:[]):mode==='rgb16-copy'?(!issue?[[mode,document.documentElement.lang==='en'?'Convert and import 8-bit layers':'변환하고 8비트 레이어 가져오기']]:[]):psbLayers?(!issue?[[mode,document.documentElement.lang==='en'?'Import separate pixel layers':'별도 픽셀 레이어 가져오기']]:[]):folder?(!issue?[[mode,document.documentElement.lang==='en'?'Import raster layers and folder names':'픽셀 레이어와 폴더 이름 가져오기']]:[]):blend?(!issue?[[mode,document.documentElement.lang==='en'?'Import two editable layers':'편집 가능한 두 레이어 가져오기']]:[]):masked?(!issue?[[mode,document.documentElement.lang==='en'?'Import separate layers and matte':'별도 레이어와 매트 가져오기']]:[]):
        mode==='layers'&&!issue?[['layers',t.ok]]:report.canFlatten?[['composite',t.composite]]:[];
      for(const [value,label] of [['cancel',choices.length?t.cancel:t.close],...choices]){
        const button=el('button',label);button.type='button';button.addEventListener('click',()=>d.close(value));controls.append(button);
      }
      d.append(title,stats);if(color)d.append(color);d.append(intro);
      if(Number.isSafeInteger(report.editableRasterBytes)&&Number.isSafeInteger(report.editableRasterLimit)){
        const mib=n=>(n/1048576).toLocaleString(undefined,{maximumFractionDigits:2});
        d.append(el('p',t.psb_editable_estimate.replace('{0}',mib(report.editableRasterBytes)).replace('{1}',mib(report.editableRasterLimit))));
      }
      if(Number.isSafeInteger(report.estimatedRgbaBytes))d.append(el('p',t.psb_memory.replace('{0}',Math.ceil(report.estimatedRgbaBytes/(1024**2)).toLocaleString())));if(report.structureInventory)d.append(structurePanel(report.structureInventory,t));d.append(list);
      if(mode==='layers'&&issue&&report.canFlatten)d.append(el('p',t.possible+' '+t.flat));
      if(mode==='visible-title-copy'&&!issue&&/^[CUT]{1,4}$/.test(report.titleCandidate)&&typeof report.titlePreview==='string'&&/^[A-Za-z0-9+/=]+$/.test(report.titlePreview)&&report.titlePreview.length<65536){
        const candidate=el('p',report.titleCandidate);candidate.id='psd-title-candidate';d.append(candidate);
        const picture=el('img');picture.id='psd-title-preview';picture.alt=report.titleCandidate;picture.style.maxWidth='100%';picture.src='data:image/png;base64,'+report.titlePreview;d.append(picture);
      }
      if(mode==="styled-title-copy"&&!issue&&validStyledPreview(report)){
        const t=report.styledTitleCandidate;
        const candidate=el("p",t.text);candidate.id="psd-styled-title-candidate";d.append(candidate);
        d.append(el("p",t.fontFamily+" · "+t.fontSize+" px · "+t.color+" · "+t.textAlign+" · X "+(t.x*1280).toFixed(1)+" / Y "+(t.y*720).toFixed(1)));
        const picture=el("img");picture.id="psd-styled-title-preview";picture.alt=t.text;picture.style.maxWidth="100%";picture.src="data:image/png;base64,"+report.titlePreview;d.append(picture);
      }
      d.append(controls);document.body.append(d);
      d.addEventListener('close',()=>{const action=d.returnValue||'cancel';d.remove();resolve(action);},{once:true});
      try{d.showModal();}catch(e){d.remove();resolve('cancel');}
    });
  }
  let inspectionRequired=false;
  function markPublicationInspection(){inspectionRequired=true;}
  function confirmPublicationInspection(){
    if(!inspectionRequired)return true;
    if(!window.confirm(document.documentElement.lang==='en'?'Have you inspected the registered media and project and confirmed that a new import is safe? If unsure, cancel.':'등록 미디어와 프로젝트를 확인했고 새 가져오기가 안전함을 확인하셨나요? 확실하지 않으면 취소하세요.'))return false;
    inspectionRequired=false;return true;
  }
  function positionedPublicationUncertain(message='PSD/PSB publication uncertain'){const e=Error(message);e.positionedPublication='uncertain';markPublicationInspection();return e;}
  async function request(file, mode, capacity, beforeApply, geometry, includeHidden=false, standardLayerOrder=false){
    let consent=false,vectorDigest=null,blendDigest=null,styledPreview=null,psbOrdinaryCount=null;
    while(true){
      const headers={'X-Cut-Studio':'local','X-Filename':encodeURIComponent(file.name),'X-PSD-Max-Layers':String(capacity),'Content-Type':'application/octet-stream'};
      if(mode==='styled-title-copy'||mode==='visible-title-copy'||mode==='vector-rectangle'||mode==='invert-adjustment'||mode==='masked-layers'||mode==='masked-blend'||mode==='normal-matte'||mode==='positioned-mask'||mode==='psb-positioned-mask'||mode==='blend-pair'||mode==='folder-children'||mode==='nested-folders'||mode==='psb-nested-folders'||mode==='ordinary-exact'||mode==='psb-ordinary-exact'||mode==='psb-ordinary-bottom-first'||mode==='rgb16-copy'||mode==='psb-layers'){
        headers['X-PSD-Project-Width']=String(geometry?.width);
        headers['X-PSD-Project-Height']=String(geometry?.height);
      }
      if((mode==='ordinary-exact'||mode==='nested-folders'&&standardLayerOrder)&&includeHidden)headers['X-PSD-Include-Hidden']='1';
      if(mode==='nested-folders'&&standardLayerOrder)headers['X-PSD-Standard-Layer-Order']='1';
      if(mode==='rgb16-copy'){
        headers['X-PSD-Project-Id']=String(geometry?.id);
        headers['X-PSD-Project-Fps']=String(geometry?.fps);
      }
      if(consent){headers['X-PSD-Confirm-Loss']='1';if(mode==='vector-rectangle')headers['X-PSD-Vector-Digest']=vectorDigest;if(mode==='visible-title-copy')headers['X-PSD-Title-Digest']=vectorDigest;if(mode==='styled-title-copy')headers['X-PSD-Styled-Title-Digest']=vectorDigest;if(mode==='blend-pair'&&blendDigest)headers['X-PSD-Blend-Digest']=blendDigest;if(mode==='normal-matte')headers['X-PSD-Normal-Matte-Digest']=blendDigest;if(mode==='nested-folders')headers['X-PSD-Nested-Folder-Digest']=blendDigest;if(mode==='psb-nested-folders')headers['X-PSB-Nested-Folder-Digest']=blendDigest;if(mode==='ordinary-exact')headers['X-PSD-Ordinary-Exact-Digest']=blendDigest;if(mode==='psb-ordinary-exact')headers['X-PSB-Ordinary-Exact-Digest']=blendDigest;if(mode==='psb-ordinary-bottom-first')headers['X-PSB-Ordinary-Bottom-First-Digest']=blendDigest;if(mode==='smart-exact')headers['X-PSD-Smart-Exact-Digest']=blendDigest;if(mode==='positioned-mask')headers['X-PSD-Positioned-Mask-Digest']=blendDigest;if(mode==='psb-positioned-mask')headers['X-PSB-Positioned-Mask-Digest']=blendDigest;}
      let result;try{result=await fetch(mode==='styled-title-copy'?'/api/psd/styled-title-copy':mode==='visible-title-copy'?'/api/psd/visible-title-copy':mode==='vector-rectangle'?'/api/psd/vector-rectangle':mode==='smart-raster'?'/api/psd/smart-raster':mode==='smart-exact'?'/api/psd/smart-exact':mode==='invert-adjustment'?'/api/psd/invert':mode==='rgb16-copy'?'/api/psd/rgb16-copy':mode==='psb-layers'?'/api/psb/editable-layers':mode==='folder-children'?'/api/psd/folder-children':mode==='nested-folders'?'/api/psd/nested-folders':mode==='psb-nested-folders'?'/api/psb/nested-folders':mode==='ordinary-exact'?'/api/psd/ordinary-exact':mode==='psb-ordinary-exact'?'/api/psb/ordinary-exact':mode==='psb-ordinary-bottom-first'?'/api/psb/ordinary-bottom-first':mode==='blend-pair'?'/api/psd/blend-pair':mode==='masked-blend'?'/api/psd/masked-blend':mode==='normal-matte'?'/api/psd/normal-matte':mode==='positioned-mask'?'/api/psd/positioned-mask':mode==='psb-positioned-mask'?'/api/psb/positioned-mask':mode==='masked-layers'?'/api/psd/masked-layers':mode==='layers'?'/api/psd/layers':'/api/psd/import',{method:'POST',headers,body:file});}catch(e){throw positionedPublicationUncertain();}
      const body=await result.json().catch(()=>({}));
      if(body?.publicationUncertain===true||consent&&!result.ok&&!(result.status===422&&body?.publicationUncertain===false)||result.status>=500)throw positionedPublicationUncertain();
      if(result.ok){
        if(!body||typeof body!=='object'||(!body.asset&&!Array.isArray(body.layers)))throw positionedPublicationUncertain();
        if(mode==='psb-positioned-mask'&&(!consent||result.status!==201||body?.mode!==mode||!Array.isArray(body.layers)||body.layers.length!==1||!body.layers[0]?.matteAsset))throw positionedPublicationUncertain();
        if(['psb-ordinary-exact','psb-ordinary-bottom-first'].includes(mode)&&(!consent||result.status!==201||body.mode!==mode||!Array.isArray(body.layers)||body.layers.length!==psbOrdinaryCount||body.layers.length<3||body.layers.length>5||body.layers.some(l=>l?.visible!==true||l?.psdRaster?.ordinaryExact!==true)))throw positionedPublicationUncertain('Invalid ordinary PSB conversion');
        if(mode==="styled-title-copy"&&(!consent||body.mode!==mode||!Array.isArray(body.layers)||body.layers.length!==1||
            !validStyledTitle(body.layers[0]?.nativeStyledTitle)||!styledPreview||
            Object.keys(styledPreview).some(k=>styledPreview[k]!==body.layers[0].nativeStyledTitle[k])))throw positionedPublicationUncertain("Invalid styled title conversion");
        return {mode,...body};
      }
      if(!consent&&body.report&&Array.isArray(body.report.issues)){
        if(['psb-ordinary-exact','psb-ordinary-bottom-first'].includes(mode)&&!blocked(body.report)){
          const q=body.report;
          if(result.status!==409||q.format!=='PSB'||q.mode!=='RGB'||q.depth!==8||q.width!==geometry?.width||q.height!==geometry?.height||
            !Number.isSafeInteger(q.layerCount)||q.layerCount<3||q.layerCount>5||q.layerCount>capacity||q.iccProfile?.state!=='srgb'||
            q.issues.length!==1||q.issues[0].code!==(mode==='psb-ordinary-bottom-first'?'psb_ordinary_bottom_first_ready':'psb_ordinary_exact_ready')||q.issues[0].level!=='notice')throw Error('Invalid ordinary PSB report');
          psbOrdinaryCount=q.layerCount;
        }
        if(mode==='ordinary-exact'&&includeHidden&&!blocked(body.report)&&!body.report.issues.some(i=>i.code==='ordinary_hidden_exact_ready'))throw Error('Invalid hidden PSD report');
        if(mode==='nested-folders'&&standardLayerOrder&&!blocked(body.report)&&!body.report.issues.some(i=>i.code===(includeHidden?'nested_hidden_exact_ready':'nested_standard_order_ready')))throw Error('Invalid standard PSD report');
        if(mode==='psb-positioned-mask'&&!blocked(body.report)){
          const q=body.report;if(result.status!==409||q.format!=='PSB'||q.mode!=='RGB'||q.depth!==8||q.width!==geometry?.width||q.height!==geometry?.height||q.layerCount!==1||q.iccProfile?.state!=='srgb'||q.issues.length!==1||q.issues[0].code!=='psb_positioned_mask_ready'||q.issues[0].level!=='notice')throw Error('Invalid positioned PSB report');
        }
        const choice=await dialog(body.report,mode);
        if(choice==='cancel')return null;
        if(mode==='psb-positioned-mask'&&choice!==mode)throw Error('Invalid positioned PSB approval');
        if(['psb-ordinary-exact','psb-ordinary-bottom-first'].includes(mode)&&choice!==mode)throw Error('Invalid ordinary PSB approval');
        if(beforeApply&&!beforeApply())return {mode:'changed'};
        if(mode==='styled-title-copy'){if(!validStyledPreview(body.report)||!body.report.issues.some(i=>i.code==='styled_title_ready'))throw Error('Invalid styled title preview');styledPreview={...body.report.styledTitleCandidate};}
        if(['vector-rectangle','visible-title-copy','styled-title-copy'].includes(mode)){if(!/^[a-f0-9]{64}$/.test(body.digest))throw Error('Invalid digest');vectorDigest=body.digest;}
        if(['normal-matte','nested-folders','psb-nested-folders','ordinary-exact','psb-ordinary-exact','psb-ordinary-bottom-first','smart-exact','positioned-mask','psb-positioned-mask'].includes(mode)){if(!/^[a-f0-9]{64}$/.test(body.digest))throw Error('Invalid digest');blendDigest=body.digest;}
        if(mode==='blend-pair'&&body.report.issues.some(i=>i.code==='blend_pair_overlay_ready')){if(!/^[a-f0-9]{64}$/.test(body.digest))throw Error('Invalid digest');blendDigest=body.digest;}
        mode=choice;consent=true;continue;
      }
      throw Error(body.error||tr().raster_data);
    }
  }
  async function psbHeaderBlocked(file){
    const header=await file.slice(0,26).arrayBuffer();
    const view=new DataView(header);
    const recognized=header.byteLength>=6&&view.getUint32(0)===0x38425053&&view.getUint16(4)===2;
    if(!recognized&&!/\.psb$/i.test(file.name))return false;
    if(!header.byteLength){
      await dialog({headerOnly:true,issues:[{code:'invalid_header',level:'block'}]},'composite');
      return true;
    }
    const response=await fetch('/api/psb/header-preflight',{method:'POST',headers:{'Content-Type':'application/octet-stream',
        'X-Cut-Studio':'local','X-PSB-Size':String(file.size)},body:header});
    const body=await response.json();
    if(!response.ok||!body.report)throw Error(body.error||tr().invalid_header);
    if(!body.report.issues.length)return false;
    await dialog(body.report,'composite');
    return true;
  }
  window.CutStudioPSDReport={request,psbHeaderBlocked,validStyledTitle,markPublicationInspection,confirmPublicationInspection};
})();
