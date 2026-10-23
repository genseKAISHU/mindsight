# M4 —— 热力图 · 情绪标注 · 情绪曲线

> 状态:已完成(2026-10-24 交付)。本文档为交付后补记的 spec,实现以代码为准。

## 目标

让「记录」长出「看见」:日历热力图呈现记录密度,八色情绪色板统一前后端,心情卡支持 LLM 自动标注,情绪曲线把两个月的心情画成一条潮线。

## 数据契约

- 情绪色板(前后端一致,`app/constants/moods.py` ↔ `constants/moods.js`):
  开心+2 / 感动+1.5 / 平静+1 / 平淡0 / 疲惫−1 / 焦虑−1.5 / 低落−2 / 愤怒−2.5
- Card.mood 沿用现有字段,不新建表。

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | /api/stats/heatmap?start=&end= | 逐日 `{date,count,mood_score,dominant_mood}`,缺省 140 天,补零,跨度上限 366 天 |
| GET | /api/stats/mood?days=30 | 近 N 天每日情绪均分与主导情绪 |
| GET | /api/stats/summary | `{total_cards,total_tags,streak_days,today_count}` |
| GET | /api/tags | 扩展:每项增加 `count`(标签下卡片数) |
| GET | /api/cards | 扩展:可选 `type`/`tag` 过滤参数(非破坏性) |

## 情绪自动标注

- 时机:创建心情卡且未手选情绪时(`card_service.create_card`)。
- 实现:`mood_service.auto_tag_mood` 走 llm 抽象层 `chat_complete`,prompt 限定八词输出,回答做容错匹配;LLM 不可用/超时/不命中一律返回 None,绝不阻塞录入。
- 人工修正:PUT /api/cards/{id} 直接改 mood。

## 前端(洞察页 /insights)

- 四枚总览瓦片(衬线大数字)。
- ECharts 日历热力图(近 20 周,双主题配色,tooltip 含主导情绪)。
- 情绪曲线:14/30/90 天切换,渐变面积,y 轴 ±3。
- 主题切换时图表用 CSS 变量取色重建。

## 测试

`tests/test_stats.py`:总览、热力图补零/自定义区间、情绪均分计算(混合情绪日)、非法日期 422。
