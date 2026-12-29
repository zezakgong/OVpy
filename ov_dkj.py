"""GUI 用的「海外 OV + 打包机本地」合并流水线。

两份解析（ov_ads / dkj_ads）逻辑零改动；这里只把它们的输出拼到一个
结果里，并共用输入框。CLI 仍然走各自的入口。
"""
import json


def ov_dkj_pipeline(text):
    """把同一份输入既跑成 OV 8 组 JSON，又跑成打包机本地扁平 JSON。

    返回的 panes 顺序：
        1. 广告配置 JSON（OV 那 8 组）
        2. 打包机本地 JSON（dkj）
        3. A面广告配置（AADConfig 片段）
        4. 各组取值（OV 摘要：哪个 ID 进了哪一组）
        5. 已识别字段（dkj 摘要：按渠道分组）
        6. 警告（合并 + 去重）
    """
    from . import ov_ads, dkj_ads

    ov = ov_ads.ov_pipeline(text)
    dkj = dkj_ads.dkj_pipeline(text)
    dkj_panes = dict(dkj['panes'])

    # 同一份输入产生两份告警 —— 把它们按文本去重，免得两个工具对同一行
    # 包名缺失都报一次
    seen, merged = set(), []
    for w in list(ov['warnings']) + list(dkj['warnings']):
        key = w.strip()
        if key in seen:
            continue
        seen.add(key)
        merged.append(w)

    dkj_summary = dkj_panes.get('已识别字段', '')
    csv_app_id = ov.get('csv_app_id', '')
    if csv_app_id:
        name_info = (' (APP name: %s)' % ov.get('csv_app_name')) if ov.get('csv_app_name') else ''
        dkj_summary = dkj_summary + '\n\n【csv】\n  APP ID                 %s%s' % (csv_app_id, name_info)

    return {
        'panes': [
            ('广告配置 JSON', ov['panes'][0][1]),         # OV 最终 JSON
            ('打包机本地 JSON', dkj_panes['最终 JSON']),  # dkj 最终 JSON
            ('A面广告配置', dkj_panes['A面广告配置']),     # AADConfig 片段
            ('各组取值', ov['panes'][1][1]),               # OV summary
            ('已识别字段', dkj_summary),                   # dkj summary
            ('警告', '\n\n'.join('%d. %s' % (i, w)
                                 for i, w in enumerate(merged, 1))
             if merged else '无'),
        ],
        'warnings': merged,
        'package': ov.get('package', '') or dkj.get('package', ''),
        # 横幅（缺 csv）只从 OV 那边来 —— dkj 跟 csv 无关
        'alert': ov.get('alert', ''),
        'notice': ov.get('notice', ''),
        'error_popup': ov.get('error_popup', ''),
    }