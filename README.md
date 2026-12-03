# 一键跑团 (Easy-TRPG) · 2.1.1

一键下载就能运行的本地ai软件，真真正正做到0基础本地部署。
免安装，免注册，免配置环境。内含聊天，跑团，酒馆，角色卡等功能。

最低配置：20系以上显卡，16G显存；或8G显存 + 32G内存。



# 如何使用 (Easy-TRPG)

<img src="tutorial/0.png" width="700">

<img src="tutorial/1.png" width="700">

<img src="tutorial/2.png" width="700">

<img src="tutorial/3.png" width="700">

<img src="tutorial/4.png" width="700">

<img src="tutorial/5.png" width="700">

<img src="tutorial/6.png" width="700">

<img src="tutorial/7.png" width="700">

<img src="tutorial/8.png" width="700">

---

## 一、下载哪个包？（点上方 Files and versions 下载）

| 文件名 | 适合谁？ |
| :--- | :--- |
| **[AI跑团工作台_Windows纯净版_2.1.1.zip](https://huggingface.co/dongfangshuo/Easy-TRPG/resolve/main/AI%E8%B7%91%E5%9B%A2%E5%B7%A5%E4%BD%9C%E5%8F%B0_Windows%E7%BA%AF%E5%87%80%E7%89%88_2.1.1.zip)** | **推荐下载**。适合有独立显卡的 Windows 电脑（本地跑模型 + 在线 API 都能用）。 |
| **[AI跑团工作台_API纯净版_2.1.1.zip](https://huggingface.co/dongfangshuo/Easy-TRPG/resolve/main/AI%E8%B7%91%E5%9B%A2%E5%B7%A5%E4%BD%9C%E5%8F%B0_API%E7%BA%AF%E5%87%80%E7%89%88_2.1.1.zip)** | 适合没显卡的轻薄本，只连在线 API。 |
| **[AI跑团工作台_Linux纯净版_2.1.1.tar.gz](https://huggingface.co/dongfangshuo/Easy-TRPG/resolve/main/AI%E8%B7%91%E5%9B%A2%E5%B7%A5%E4%BD%9C%E5%8F%B0_Linux%E7%BA%AF%E5%87%80%E7%89%88_2.1.1.tar.gz)** | Linux 系统专用。 |

---


## 二、版本更新记录（最新在前）

> [查看独立完整更新日志子页面 (CHANGELOG.md)](./CHANGELOG.md)

<details open>
<summary><strong>v2.1.1 · 重要更新与问题修复（当前最新）</strong></summary>

- **重要更新**：
  - **多卡 Vulkan 独显优先与显存自适应**：多显卡 Vulkan 自动跳过核显并用 `--device` 锁定独显，探测显存同步用于上下文分档；显存余量紧张时自动切换 `q4_0` KV 与安全上下文。
  - **诊断日志与一键更新增强**：`llama-server.log` 首行新增版本号、后端、显存/内存、`low_spec`、`batch` 与各后端探测耗时；支持字母后缀版本比较并同步更新 `CHANGELOG.md`。
- **问题修复（Debug）**：
  - **修复桌面冷启动 / 慢盘误切纯 CPU**：显卡探测超时由 `4.5s` 提升至 `30s`、绝不缓存 CPU 回退结果；`nvidia-smi` 增加 `System32`/`NVSMI` 回退并在失败时仍主动尝试 CUDA 12/13。
  - **修复繁体/非简体中文路径编码乱码**：`GGML_BACKEND_PATH` 改为纯 ASCII 相对路径并锁定 `cwd=engine/llama`。
  - **修复本地 Qwen3.8 Jinja 500 报错**：自动将对话中段/尾部 `system` 消息折叠至邻近 `user` 轮次（保留首条 system KV 缓存前缀）。

</details>

<details>
<summary><strong>v2.1 · 重要更新与问题修复</strong></summary>

- **重要更新**：
  - **全面中英文双语体验**：界面文本、9 大内置剧本与配套角色卡/开局卡/规则引擎全面支持中英一键切换，未自定义修改的内置剧本随语言自动同步。
  - **剧本整合与交互开局**：《灰雾钟楼：圣女与审讯官》《00:07 雾港断时钟》《太虚劫：魔教卧底》《霓虹裂隙 2089》《星陨边境：三人小队》无损整合至《高级跑团》新对话选单；《极速跑团》新增 5 维交互开局页；《特警2》经典模式前置设为默认。
  - **重大决策才判定**：重构《特警2》及全部内置规则的自动判定机制，仅高风险/重大决策才投骰；新增通用历史面板精简器、本地防爆窗安全钳位、专业模式单对话临时参数与桌面端左侧对话栏折叠按钮，并彻底移除「旅人」多余人设。
- **问题修复（Debug）**：
  - 修复长对话写完正文后突然截断（丢失 `<details>` 状态面板与行动推荐）：自适应锚定 1～3 轮完整面板范例防退化、补充尾部格式延续指令、收紧循环检测避免多 NPC 模板误截、过滤 FTS5 `<think>` 串扰并增加缺面板单次自动续写兜底。
  - 修复多对话并发生成时思考/正文串台、深度思考中途卡死/重生成死锁、多分片 GGUF 模型大小只算第一片、流式结束回弹以及 Strata/`llama-server` 误杀问题。

</details>

<details>
<summary><strong>alpha 2.0 · 重要更新与问题修复</strong></summary>

- **重要更新**：全新 SQLite WAL + FTS5 存储（支持全文检索、分支与 Swipe）、React 19 简单/专业双模式与手机竖屏适配、升级 `llama.cpp b12726` 与 `Strata v0.2.21` 双引擎、完整视频抽帧 + 音轨多模态管线，以及 SillyTavern 角色卡/预设与 OpenAI/Claude/Gemini 原生协议支持。
- **问题修复（Debug）**：解决同模型重复加载、端口同步与长对话断连抖动，修复重生成丢失视频音轨上下文及 `.mov`/HEVC 视频兼容问题。

</details>

---


## 三、推荐模型（软件【下载】里可直接下）

| 模型名字 | 适合干嘛 | 电脑配置建议 |
| :--- | :--- | :--- |
| [**Dongfangshuo-27B-v4**](https://huggingface.co/dongfangshuo/Dongfangshuo-Qwen3.8-27B-NSFW-v4) | **跑团 / 聊天主力** | 16G 显存 选 Q4_K_M · 12G 显存 选 Q3_K_M |
| [**Dongfangshuo-27B-Novel**](https://huggingface.co/dongfangshuo/Dongfangshuo-Qwen3.8-27B-NSFW-Novel) | **写小说专用** | 16G 显存 选 Q4_K_M · 12G 显存 选 Q3_K_M |
| [**Dongfangshuo-Flash-Next**](https://huggingface.co/dongfangshuo/Dongfangshuo-Qwen3.8-Flash-Next-NSFW) | **跑团 / 聊天主力** | 8G/16G 显存 + 32G/64G 电脑内存 |
