# Third-party notices

筑境 HomeRealm 的原创代码、主题与项目素材以 MIT License 发布（见 `LICENSE`）。
以下第三方组件、字体和服务不在该 MIT 授权范围内，分别保留其原许可。
本仓库只把前端构建产物、数据和静态桥接脚本放在一起；各 JS/CSS 产物中原有的
版权与许可注释均已保留。下列清单覆盖主要直接组件，完整声明以产物内部注释为准。

| 组件 | 用途 / 位置 | 许可 | 版权 / 来源 |
|---|---|---|---|
| React, React DOM, Scheduler | 前端界面运行时；`site/assets/index-*.js` 等产物 | MIT | Copyright (c) Meta Platforms, Inc. and affiliates. 许可文本：`licenses/React-LICENSE.txt` |
| three.js | 2D / 3D 预览与立面渲染；`site/assets/*.js` 中的 Three.js 模块 | MIT | Copyright © 2010-2026 three.js authors. 许可文本：`licenses/Three.js-LICENSE.txt` |
| lucide-react 1.70.0（Lucide Icons） | 图标集；各产物中的 `@license lucide-react` 注释 | ISC | Copyright (c) 2026 Lucide Icons and Contributors. 许可文本：`licenses/lucide-LICENSE.txt` |
| pdf-lib | PDF 生成相关模块（含其打包的附属模块） | MIT | Copyright (c) 2019 Andrew Dillon. 许可文本：`licenses/pdf-lib-LICENSE.md` |
| pako | 压缩 / 解压（随 PDF 相关模块打包） | MIT | Copyright (C) 2014-2017 by Vitaly Puzrin and Andrei Tuputcyn. 许可文本：`licenses/pako-LICENSE.txt` |
| tslib | TypeScript 运行时辅助模块 | 0BSD | Copyright (c) Microsoft Corporation. 许可文本：`licenses/tslib-LICENSE.txt` |
| GSAP 3.13.0 | 状态与交互微动效；`site/assets/vendor/gsap.min.js` | GreenSock Standard License | Copyright 2025, GreenSock. All rights reserved. 标准许可：<https://gsap.com/standard-license>. 文件头注释及版本页保持不变；`licenses/GSAP-NOTE.txt` |
| Noto Sans SC | 中文正文无衬线字体；`site/assets/noto-sans-sc-*.woff2` | SIL Open Font License 1.1 | Google / Adobe 及 Noto 字体贡献者；`licenses/OFL-NotoSansSC.txt` |
| PT Sans | 既有字体文件；`site/fonts/PTSans-*.ttf` | SIL Open Font License 1.1 | ParaType；`licenses/OFL-PTSans.txt` |
| Source Han Serif SC（思源宋体） | 标题衬线字体；`site/fonts/source-han-serif-sc-heavy.ttf` | SIL Open Font License 1.1 | Adobe 及 Source Han 字体贡献者；`site/fonts/OFL-SourceHanSerif.txt` |
| Vollkorn | 标题拉丁衬线字体；`site/fonts/vollkorn-600-normal.woff2` | SIL Open Font License 1.1 | Friedrich Althausen；`site/fonts/OFL-Vollkorn.txt` |
| Hanken Grotesk | 正文拉丁字体；`site/fonts/hanken-grotesk-*.woff2` | SIL Open Font License 1.1 | Hanken Design Co.；`site/fonts/OFL-HankenGrotesk.txt` |
| Newsreader | 小字注记字体；`site/fonts/newsreader-400-normal.woff2` | SIL Open Font License 1.1 | Production Type；`site/fonts/OFL-Newsreader.txt` |

## 说明

- 上述许可文本随仓库保存在 `licenses/`。OFL 字体许可也随字体文件放在相关字体目录。
- `site/assets/` 中的第三方库许可证与版权注释是构建产物的一部分，再分发时不应删除。
- 本项目与 GreenSock、Meta、Google、Adobe、Lucide、three.js、Andrew Dillon 等版权方没有
  隶属或背书关系。
- 如果第三方组件清单有遗漏，欢迎以 issue / PR 指出；以组件随附的许可证为准。
