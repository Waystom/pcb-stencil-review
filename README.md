# PCB 改版钢网开口复核助手

**先看这次设计改了什么，再看上次工厂改了什么。** 输入同一单板的新旧版本，生成按元件位号和焊盘号定位的顶层锡膏开口差异清单。若附带旧版钢网制作稿，单独比较它与旧设计，避免把工厂的历史调整误算成本次改版。

![合成样板的开口叠图，五项设计变化与两项历史制作调整分开呈现](docs/preview.svg)

Python 3.10+ · [Apache-2.0](LICENSE) · 本地运行 · [验收记录和限制](docs/validation.md)

## 用一分钟试跑

以下命令适用于 Linux 和 macOS。Windows 可用 `py -m venv .venv` 建立环境，在 PowerShell 中执行 `.venv\Scripts\Activate.ps1` 激活。自带样例只需要 Python 环境，无需安装 EDA 或申请模型密钥。

```sh
git clone https://github.com/Waystom/pcb-stencil-review.git
cd pcb-stencil-review
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
stencil-review examples/base.json examples/rev-b.json --history examples/factory-demo.json --out out/demo
```

双击 `out/demo/review.html`。浏览器在本地显示叠图，橙色虚线是旧设计，绿色实线是对比版本，灰色是未变开口。点击 **R1.1** 查看局部叠图，确认 X 增加 0.65 mm、Y 减少 1.2 mm。切换到 **历史制作** 查看模拟制作稿中 C1.2 和 U1.9 的缩小量。按 Esc 或点击“查看全板”返回总览。

同目录的 `review.json` 提供机器可读结果。已有同名报告时程序拒绝覆盖，重跑请更换 `--out` 路径。

## 四个可复现实例

| 场景 | 运行命令 | 预期结果 |
| --- | --- | --- |
| 仅重排光圈编号与绘制顺序 | `stencil-review examples/base.json examples/renumbered.json --out out/same` | 30 个开口不变，0 项差异 |
| 改版时原点也变了 | `stencil-review examples/base.json examples/rev-b.json --out out/revision` | 平移 (−10, −5) mm 后，2 处移动、1 处改形、1 处删除、1 处新增 |
| 定位点矛盾 | `stencil-review examples/base.json examples/conflict.json --out out/conflict` | 两个基准点的偏移相差 0.1 mm，退出码 2，不生成报告 |
| 历史制作稿 | `stencil-review examples/base.json examples/rev-b.json --history examples/factory-demo.json --out out/history` | 本次设计 5 项，历史制作 2 项，分别统计 |

数据为项目自建的合成测试样例。[查看逐项标注和输入格式](examples/README.md)

## 对比自己的板子

### 嘉立创 EDA 专业版工程

先保存两个版本，保留各自的 `.eprj3` 文件和同级的 `pcb/`、`sch/` 目录。启动[嘉立创 EDA 专业版桌面客户端](https://lceda.cn/page/download)，使用半离线或离线模式。已在 Linux x64 的 4.1.140 版验证。

```sh
stencil-review old/board.eprj3 new/board.eprj3 --out out/board
```

如果系统找不到 `lceda-pro`，加上 `--eda "/path/to/lceda-pro"`。工具通过 CLI 查询可写工程目录，在临时副本中打开唯一一张 PCB，等待工程树和画布就绪，读取元件焊盘中心并在内存中导出 Gerber。每个副本使用单独的离线会话，结束后关闭并清理副本。它读取磁盘上已保存的版本，不读取编辑器中尚未保存的改动。

### 已导出的 Gerber

```sh
stencil-review old.zip new.zip --out out/zip
stencil-review old.GTP new.GTP --same-origin --out out/paste
```

- ZIP 需包含唯一的 `.GTP`，可带一个闭合直线板框 `.GKO`。两侧板框平移后须完全重合。
- 裸 `.GTP` 缺少定位基准，只有确认同原点、同方向时才加 `--same-origin`。它不能绕过已发现的基准冲突。缺少焊盘表时，程序无法可靠识别移动，会把未配对开口列为新增或删除并标注待核。
- 已有位号、焊盘中心和基准点时，可按 [base.json](examples/base.json) 编写毫米单位清单。使用 `--history` 附加旧版制作稿。制作稿缺少焊盘表时，使用旧设计的焊盘坐标核对归属。
- 退出码 0 表示复核完成。加 `--fail-on-change` 后，本次设计有差异返回 1，只有历史制作差异仍返回 0。输入、基准或导出失败返回 2。

## 使用边界

首版处理单板顶层、同方向平移和受支持的正片 Gerber。对称板框无法单独证明方向正确。遇到圆弧轮廓、复杂宏、负片或多板工程等不支持的输入会停止并提示人工复核。程序不会认定实物钢网可以复用，也不会把未提供的历史制作差异计为零。请仅使用可信工程，分享报告前检查其中的文件名、位号和几何数据。

## 开发与验证

```sh
python -m pip install -e ".[dev]"
python -m pytest -q
ruff check stencil_review tests
ruff format --check stencil_review tests
```

接下来计划补齐独立的嘉立创 EDA 单板测试工程、圆弧板框和多开口焊盘案例。欢迎通过 [Issues](https://github.com/Waystom/pcb-stencil-review/issues) 提供可公开的最小反例，请移除客户信息和订单资料。

[嘉立创 EDA 工具生态赛道](https://oshwhub.com/activities/ai-hardware-tool-ecosystem) · #嘉立创EDA AI生态热身赛
