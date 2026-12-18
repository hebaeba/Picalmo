"""Keep .psm and .psa enum values compatible with the Japanese originals."""
from language import CURRENT

OPTIONS = {
    'mode': {
        '移動': 'Move',
        '横スキャン': 'Horizontal scan',
        '写真（ズーム・パン）': 'Photo (zoom and pan)',
    },
    'fit': {
        '切り抜き': 'Crop',
        '全体表示（単色）': 'Fit (solid background)',
        '全体表示（ぼかし）': 'Fit (blurred background)',
    },
    'direction': {
        '左→右': 'Left to right',
        '右→左': 'Right to left',
        '上→下': 'Top to bottom',
        '下→上': 'Bottom to top',
        'スキャン無し': 'No scan',
    },
    'transition': {
        'なし': 'None',
        'フェード': 'Fade',
        'クロスフェード': 'Crossfade',
        'プッシュ': 'Push',
        'ワイプ': 'Wipe',
        'ディゾルブ': 'Dissolve',
        'グリッター': 'Glitter',
        'スイッチ': 'Cut',
        'ズーム': 'Zoom',
        'パン': 'Pan',
        '回転': 'Rotate',
        'スライド': 'Slide',
        '暗転': 'Fade to black',
        'スプリット': 'Split',
        'カバー': 'Cover',
        'クラッシュ': 'Crash',
    },
    'transition_dir': {
        '左': 'Left',
        '右': 'Right',
        '上': 'Up',
        '下': 'Down',
    },
    'sort': {
        '手動順': 'Manual order',
        '保存年月日順': 'File date',
        '撮影年月日順': 'Date taken',
    },
}


def convert_options(record, fields, *, saving):
    for field in fields:
        if field not in record:
            continue
        pairs = OPTIONS[field]
        for original, english in pairs.items():
            if record[field] in (original, english):
                record[field] = original if saving or CURRENT == 'ja' else english
                break


def convert_scenes(project, *, saving):
    if 'default_direction' in project:
        option = {'direction': project['default_direction']}
        convert_options(option, ('direction',), saving=saving)
        project['default_direction'] = option['direction']
    for scene in project['scenes']:
        if saving and scene.get('mode') in ('スキャン', 'Scan'):
            scene['mode'] = '横スキャン'
        convert_options(scene, ('mode','fit','direction','transition','transition_dir'), saving=saving)
        if not saving and scene.get('mode') in ('横スキャン', 'Horizontal scan'):
            scene['mode'] = 'スキャン' if CURRENT == 'ja' else 'Scan'
