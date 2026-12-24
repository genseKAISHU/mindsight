# 本机运维

安装、启动与测试见 [README](../README.md)。开发阶段见 [任务看板](TASKS.md)。

## 结构化数据备份与恢复

在 backend 目录执行：

```powershell
python -m scripts.database_backup backup "D:/backups/mindsight.json"
python -m scripts.database_backup restore "D:/backups/mindsight.json" --database mindsight_restore_check
```

请先建立备份文件的父目录及一个独立的空 MySQL 库（库名以 mindsight_restore_ 开头，字符集 utf8mb4）。账号需要源表读取与锁表权限，以及恢复库的建表和写入权限。备份期间短暂阻塞项目表写入；目标文件已存在、备份版本不符、恢复库已有数据或恢复表不可事务回滚时会拒绝操作。文件以明文保存于本机指定路径，包含用户内容和材料路径。

v1 保存八张项目表的行，包括经历、草稿、会话、引用、卡片关系和原时间戳。文件路径只是记录，关联的原始文件、模型和 .env 需分别保管。向量库属于可重建数据；首次启动恢复库时应给它单独的向量目录，确认模型配置后再重建。恢复命令只填充隔离库，不切换当前应用。
