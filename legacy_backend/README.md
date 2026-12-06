# 旧后端文件备份

这里的文件**不参与运行**，仅用于追溯合并前的代码：

- `root_misfiled/app_main_original.py`：合并前的 C 后端 `app/main.py` 副本
- `root_misfiled/app_router_original.py`：合并前的 C 后端 `app/router.py` 副本
- `root_misfiled/main.py`：误放在项目根目录的 A 后端入口副本
- `root_misfiled/database.py`、`models.py`、`llm_client.py`、`seed_data.py`：误放在根目录的 A 模块副本
- `root_misfiled/services/`：旧的 `services/judge.py`、`services/stats.py`
- `root_misfiled/knowledge_points_8.json`：旧的 8 个英文知识点数据

统一入口是项目根目录的 `main.py`；A 模块拆分到 `ctutor/`，C 模块仍在 `app/`。
