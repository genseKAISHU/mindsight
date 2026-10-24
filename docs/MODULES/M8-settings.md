# M8 —— 设置页 + 模型切换面板 + Markdown 导入导出

> 状态:已完成(2026-10-24 第三轮交付)。spec 交付后补记。

## 目标

CCswitch 式 Provider 面板:不动代码、不重启服务,在页面上切换 Ollama / OpenAI 兼容 / Mock 三类模型服务并即时生效;附带全量卡片的 Markdown 导入导出。

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | /api/settings | 当前配置(api_key 只回传是否已设置) |
| PUT | /api/settings | 保存:白名单键写回 .env(其他行原样保留)+ 进程内热生效 |
| POST | /api/settings/test | 连通性测试:传表单值则临时应用,测完自动还原,不落盘 |
| GET | /api/settings/export.md | 全部卡片导出 Markdown(attachment 下载) |
| POST | /api/settings/import | 解析导出格式建卡(类型/情绪/标签保留,时间为导入时刻) |

## 热生效机制

`_live_apply`:白名单键同时写 `os.environ` + `setattr(app.config)` + 清空 `llm._instances` 缓存。
provider 各读取点都是动态读(config 属性 / os.getenv),因此切换即时生效;向量库不受影响。

## 连通性测试(三步探测,失败不中断)

- Ollama:① `/api/tags` 可达性与已装模型 ② `embed_texts` 向量维度 ③ `/api/chat` 生成应答(45s 超时,冷加载含在内)
- OpenAI 兼容:① `/models` 带 Bearer 探测 ② `embed_texts`
- Mock:直接通过

## Markdown 格式

```
### [心情] 2026-10-24 21:32 | 情绪: 平静 | #生活 #跑步

正文……

---
```

导入解析同样的头格式,逐卡独立建卡(触发向量索引与标签关联),坏片段跳过不中断,返回 `{imported, skipped}`。

## 前端

设置页 `/settings`(侧栏齿轮入口):Provider 三卡选择 → 条件表单 → 「测试连通性」(分步结果面板:绿/红圆点+毫秒+明细)→「保存并生效」;数据区导出下载链接 + 粘贴导入;关于区版本信息。

## 测试

`tests/test_settings.py`(6 例):读取、写 .env 且保留原键、非法 provider 422、mock 连通性、导出→导入往返(+2 张)、无卡片头内容 0 导入。
fixture 注意:update 测试会 `_live_apply` 污染进程状态,teardown 必须强制还原 mock 并清 `_instances`。
