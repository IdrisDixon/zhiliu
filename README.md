# 知流

双击 [启动知流.command](启动知流.command)，打开 [本地首页](http://127.0.0.1:8926/)。建议安装 Python 3.13。首次启动会在项目内安装翻译依赖，首次翻译时下载约 67 MB 的英译中语言包。无需 API 密钥或 GPT 客户端。终端窗口保持开启。按 Control + C 停止。

## 全球新闻

打开[全球新闻](http://127.0.0.1:8926/#world)。页面显示最近 7 天的报道，按洲、国家或地区、媒体和关键词组合筛选。选择综合排序时，近期不同地区和媒体的报道交错出现。切换最新可按发布时间倒序读。电脑上还可点击地图中的蓝点或国家列表筛选。

地点依据中英文标题和导语中的地名、常用简称和人物识别。一条报道可对应多个国家，各国篇数相加可超过总数。没有明确地区的报道归入其他。地名匹配会有遗漏和误判，可用中英文关键词补查。

- 国际媒体包括 BBC News、CNN、NPR、德国之声、France 24、NHK、共同社、韩联社，另有 BBC 中文和联合国新闻。
- 路透社取自明确标有 Reuters 来源的 CNA 报道，美联社取自 PBS 的 Associated Press 署名稿。原文按钮跳转至相应刊载页。德国之声中文源不可用时尝试 FeedX，保留 DW 链接与原始日期。
- 科技和财经来源包括 The Verge、TechCrunch、CNBC、金融时报、Hacker News 和 Product Hunt。部分原站有订阅限制。

英文报道优先提取原站提供的导语，本地翻译标题和导语。点击标题可对照英文。原站仅提供标题且无法获取导语时，列表标注标题译文。机器翻译会有误差，数据和引语请核对原文。国内首页保持原有栏目，新增媒体进入全球新闻、跨站搜索与每日简报。

## 本地运行

双击启动脚本可自动安装依赖。手动运行时，首次先执行 `python3 setup_translation.py`。项目使用 `.runtime` 隔离翻译依赖，`.models` 保存通过 SHA-256 校验的模型，`data/translations.sqlite3` 缓存近期译文。

```sh
python3 app.py
python3 app.py --refresh
python3 app.py --export
```

第一条启动网站。运行时每 60 分钟自动采集，休眠后恢复或重新启动时检查是否需要补抓。第二条立即更新并退出。第三条导出今天的 Markdown 简报，还可指定日期，如 `python3 app.py --export 2026-12-28`。时间均按北京时间计算。

- 在首页按 / 搜索最近 7 天新闻。打开报道查看来源、摘要和原文。收藏长期保留。
- 每日简报按天查看近期收录的内容，最多回看 30 天。首次启动的历史数据取决于媒体提供的文章。简报随采集更新，导出的 Markdown 保留导出时的版本。
- 在订阅源中开关媒体，或添加可公开访问的 HTTPS RSS、Atom 地址。自定义源只读取文字。内置媒体的配图由浏览器从原站加载，离线时仍可查看本地文字。
- 文章、订阅和收藏保存在 `data/news.sqlite3`。复制项目到别处使用时可单独备份 data 文件夹。服务仅监听本机。
- 通过 `python3 app.py --interval 0` 关闭自动更新。指定非零分钟数的最小间隔为 10 分钟。

## 摘要与来源

内置来源和栏目见 [sources.json](sources.json)。公开列表与订阅源的输入只保留标题、导语摘录、日期、来源和相关链接。按链接和规范化标题去重，标题相似度高、时间接近且数字一致时合并，保留相关报道。简报优先有内容、较新、不同来源共同报道的新闻，并平衡类别。每期最多十条。

中文摘要摘自媒体提供的导语，英文摘要经本地机器翻译。如需另行编辑，可先导出 Markdown 文件。

翻译使用 [Argos Translate](https://github.com/argosopentech/argos-translate) 的英译中 1.9 模型包，原始 [OPUS-MT 模型](https://github.com/Helsinki-NLP/Opus-MT) 由 Jörg Tiedemann 和 Santhosh Thottingal 等开发，采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 许可。模型权重未修改。地图用 [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/) 公共领域数据生成，脚本在 `tools/map_data.py`，站点只加载本地文件。

## GitHub Pages

1. 新建以 main 为默认分支的 GitHub 仓库。提交源码、assets、tests、sources.json 及隐藏的 `.github/workflows/pages.yml`。保留 .gitignore，排除本地 data、测试截图、dist 和私有缓存。可直接使用项目内的源码压缩包。
2. 在仓库 Settings → Pages → Build and deployment 将 Source 设为 GitHub Actions。
3. 在 Actions 中运行 Zhiliu on GitHub Pages。之后推送 main 或每小时第 23 分钟的计划任务都会触发构建。部署完成后工作流会显示访问地址。计划任务受 GitHub 排队与仓库设置影响。
4. 修改仓库的 sources.json 管理公开站点的来源。部署前确认每个来源允许所选范围的公开展示，尤其是图片和导语。不要把带私人令牌的订阅地址放进仓库。

工作流在构建阶段安装依赖、翻译英文导语，单独缓存语言包和公开数据。工作流使用独立的 .pages-cache 目录，缓存丢失时从公开源重建，历史覆盖会缩短。单个源失败保留旧条目，全部失败时停止部署。只发布 dist 内的静态文件。访客的筛选和收藏保存在各自浏览器中，清除网站数据会删除这些记录。刷新按钮重新读取最近一次发布的版本。在线站点不执行本地 Python 脚本，也不提供任意 RSS 添加入口。

本地预览静态版，无需登录 GitHub。

```sh
python3 pages.py
python3 -m http.server 8927 --bind 127.0.0.1 --directory dist
```

打开[静态版全球新闻](http://127.0.0.1:8927/#world)。直接双击 HTML 无法读取 JSON。项目子路径下的部署使用相对地址。

[GitHub Pages 工作流文档](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)

## 验证

```sh
python3 -m unittest discover -s tests
```

浏览器回归测试仅在开发时需要 Node.js、Playwright 和 Chromium。先完成本地抓取和静态构建，再在项目目录执行以下命令。测试复制当前新闻库到临时目录，不修改个人数据。

```sh
node tests/ui.cjs
node tests/pages.cjs
```

加上环境变量 `LIVE=1` 会额外验证添加真实 RSS 和移除来源。
