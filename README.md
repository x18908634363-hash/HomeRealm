# 筑境 HomeRealm — 自建房平面布局与立面装饰工作台

> **本地优先，一条命令启动。** 平面布局、立面装饰、2D / 3D 预览都在自己的电脑里完成，
> 项目数据只保存在本机。  
> GitHub 仓库：**<https://github.com/x18908634363-hash/HomeRealm>**

![筑境 HomeRealm](site/assets/brand-og.webp)

## 快速开始（豆包 / 其他电脑）

只需要 **Python 3.9+**（标准库即可，不需要 pip 安装任何包、Node.js 或数据库）。

```bash
git clone https://github.com/x18908634363-hash/HomeRealm.git
cd HomeRealm
python3 start.py
```

启动后会打印类似 `http://127.0.0.1:8787/` 的本地地址，并自动打开默认浏览器。
8787 被占用时会自动换到下一个空闲端口；服务只监听本机 `127.0.0.1`。

- **Windows**：可直接双击仓库里的 `start.bat`（或运行 `py -3 start.py`）。
- **macOS / Linux**：可直接运行 `./start.sh`（或 `python3 start.py`）。
- **没有浏览器 / 自动化环境**：运行 `python3 start.py --no-browser`，然后访问它打印的地址。
- 没有 `git` 也可以在 GitHub 仓库页面点击 **Code → Download ZIP**，解压后运行 `start.py`。

如果希望由豆包帮你操作，可以直接给它这段指令：

> 请到 GitHub 找到 `x18908634363-hash/HomeRealm`。克隆（或下载解压）后运行 `python3 start.py`，
> 然后打开它打印的本机地址。这个本地应用只需要 Python 3.9+，不需要 pip install。

> 说明：HomeRealm 是**本机浏览器界面**，不是 MCP 工具服务；豆包可以在有网络的情况下读取仓库、
> 给出运行指令。如果它具备终端或浏览器操作能力，也可以按上述步骤在本机运行和操作界面；
> 它不能通过 MCP 直接调用编辑器内部功能。完整的 AI 助手运行说明见 [`AGENTS.md`](AGENTS.md)。

## 功能

- **平面布局**：墙体、门窗、洞口、家具、房间、层高、屋顶层、附属用房，多选/检测、
  彩平图导出等。
- **立面装饰**：风格、门窗套、檐口线脚、柱类、墙裙、栏杆、灯具、屋面设置、造型构件等。
- **三维预览**：在布局与立面编辑中切换 2D / 3D 查看。
- **项目与方案**：新建房屋、选择布局、自动保存、项目列表、方案切换、复制、删除、
  按布局新建、调整归属。
- **教学引导**：客户建档 → 选择外观 → 选择布局 → 平面布局 → 立面装饰。
- **本地保存**：修改内容自动保存到 `data/local-projects.json`，刷新或重启后仍然保留。

已移除：登录/账号/退出、渲染图、报价、施工图、积分充值等入口与页面。

## 界面与品牌

- 品牌：**筑境 HomeRealm**；暖砂纸面、墨青墨色，深叶绿承担操作与选中状态，铜色保留为
  品牌注记（LOGO、小字、栏目标记、图版边线）。
- LOGO / 图标：`site/assets/brand-mark.svg`、`site/assets/brand-lockup.svg`、`site/favicon.svg`。
- 美术方向：**建筑手帖（Garden）** —— 以暖砂纸本、墨色线稿与衬线标题建立建筑出版物的气质；
  卡片去阴影、去渐变，改用纸面层次、细线与方形图版。主题来源：Hallmark「Garden」。
- 样式：`site/assets/tokens.css`（颜色 / 字体 / 间距令牌）、`site/assets/base.css`、
  `site/assets/brand.css`、`site/assets/layout.css`（版式重排）、`site/assets/folio.css`
  （美术层，包含 Hallmark 戳记、字体声明、纸面与图版规则）。
- 字体：标题 `Vollkorn` + `Source Han Serif SC`（思源宋体 Heavy）；正文 `Hanken Grotesk` +
  `Noto Sans SC`；小字注记 `Newsreader`。字体文件与 OFL 许可文本在 `site/fonts/`、
  `licenses/`。
- 动效：本地 `gsap.min.js` 3.13；仅做状态动效（按钮按压反馈、平面/立面切换），遵循
  `prefers-reduced-motion`。不使用滚动驱动的装饰动画。
- 平台与 SEO 信息：`site/index.html`、`data/api/site-seo.json`、`data/api/site-settings.json`。
- 预览图：`preview-home.png`、`preview-new.png`、`preview-facade.png`。

## 目录

| 目录 / 文件 | 内容 |
|---|---|
| `site/` | 前端站点（HTML、JS、CSS、3D/立面/户型素材、字体、教学示例） |
| `data/api/` | 本地接口数据（会话、站点设置、服务状态、协议等） |
| `data/layouts/` | 布局列表与布局详情（含可导入编辑器的 `templateJson`） |
| `data/effects/` | 立面效果与关联布局数据 |
| `data/images/` | 效果图（已压缩为 WebP 以减小仓库和下载体积） |
| `server.py` | 本地静态资源 + API 服务（Python 标准库） |
| `start.py` | 一键启动器：找空闲端口、启动服务、打开浏览器 |
| `start.bat` / `start.sh` | Windows / macOS·Linux 启动脚本 |
| `AGENTS.md` | 给 AI 助手的本地运行快速说明 |
| `scripts/static-api.js` | 可选的纯静态版的浏览器 API 桥接（IndexedDB 项目存储） |
| `scripts/build_pages.py` | 可选：生成纯静态站点（GitHub Pages 等静态托管） |
| `licenses/`、`THIRD_PARTY_NOTICES.md` | 第三方组件与字体许可 |
| `ASSETS.md` | 项目素材与 AI 生成来源声明 |
| `data/local-projects.json`、`data/previews/` | 本地运行时数据（不入库） |

## 本地数据与隐私

- 项目数据保存在本机的 `data/local-projects.json`，方案封面保存在 `data/previews/`；
  服务只监听 `127.0.0.1`，不需要联网，也没有登录或云端同步。
- `.gitignore` 排除了本地项目数据、运行时封面图和构建产物，避免用户设计数据被意外提交。
- 本仓库不包含登录态；`data/api/session.json` 是本地演示会话，其中的手机号已清空，
  不包含可识别的个人账号信息。
- 公开贡献或分发时，请自行检查导入的照片、客户资料和第三方图纸的授权。

## 开源许可与素材来源

- **原创代码、主题与项目素材**：MIT License，见 `LICENSE`。
- **第三方组件 / 字体**：不属于上述 MIT 授权；保留各自许可，见 `THIRD_PARTY_NOTICES.md`
  与 `licenses/`。前端构建产物内的原始版权注释保持不变。
- **AI 生成声明**：项目维护者声明原创应用代码、界面、户型/立面数据与效果图由生成式 AI
  工具生成或辅助制作。详见 `ASSETS.md`。该声明是来源说明，不是法律保证。
- 本仓库目前包含**预构建的前端产物**及主题/桥接/服务端代码；原始 Vite 前端工程源码
  未包含在内。第三方版本以构建产物中的注释和许可文件为准。

## 可选：纯静态站点

不需要本地 Python 也能运行的版本可通过 `scripts/build_pages.py` 生成：

```bash
python3 scripts/build_pages.py --out _site
python3 -m http.server 8080 --directory _site
```

脚本会把目录数据快照到 `static-api/`、把效果图整理到 `facade-images/`、注入
`scripts/static-api.js` 并生成 `404.html`。静态版的项目数据存进浏览器的 IndexedDB，
不跨浏览器/电脑同步。如果源码仍使用高分辨率原图，可选装 `requirements-pages.txt`
中的 Pillow 并加 `--optimize-images` 将图片转为 WebP（本仓库当前已使用压缩后的图片）。

## 说明与限制

- 方案编辑具备自动保存与 `configVersion` 冲突校验；项目/方案支持重命名、复制、删除、
  按布局创建及调整归属。
- 局部模板缺失的详情在 `server.py` 内用同类模板兜底，保证列表内卡片都能打开。
- 清空本地数据：停止服务，删除 `data/local-projects.json` 与 `data/previews/`，再启动。
- 项目列表在没有生成封面时，会先用该方案所选户型的平面图作封面，随后仍可被用户上传/生成的
  封面覆盖。
- 本地版接口只有 `127.0.0.1` 上的 HTTP API，没有公网服务或 MCP 端点；不要把端口直接暴露到
  公网。
- 仓库内效果图为便于分发已压缩为 WebP；如需无损原图请在本地保留备份。
