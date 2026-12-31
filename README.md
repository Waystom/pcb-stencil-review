# PCB 改版钢网开口复核助手

**改版后，旧钢网还能用吗？** 先核对两版设计，再把旧钢网制作稿与新版直接对齐。自建测试板从 A 改到 B，U1.11 从一整窗变成四小窗，开口面积减少了 **26.975%**。换成只改丝印的 S 版，设计开口完全重合，但模拟制作稿里的两处历史缩窗仍需核对。

[![演示封面。独立测试板两版顶层锡膏开口的分层示意，点击观看视频](docs/cover.jpg)](https://waystom.github.io/pcb-stencil-review/)

[▶ 观看 1 分 36 秒演示](https://waystom.github.io/pcb-stencil-review/) · [旋转分层图](https://waystom.github.io/pcb-stencil-review/demo.html#layers) · [只改丝印](https://waystom.github.io/pcb-stencil-review/silk.html#layers-production) · [等面积改形](https://waystom.github.io/pcb-stencil-review/geometry.html#proof=TP3.1) · [视频时间点与验收证据](docs/validation.md)

工具通过嘉立创 EDA 专业版 CLI 读取已保存工程的副本，也可直接比较 Gerber 文件。比较顶层锡膏开口，根据焊盘信息定位位号和引脚。在本机运行，无需接入大模型或上传工程到演示网站。

| 想确认的问题 | 打开哪份清单 | 测试板 A、B 与模拟制作稿的结果 |
| --- | --- | --- |
| 设计改了哪里？ | 本次改版，旧设计 → 新设计 | 6 项变化，涉及移动、改形、分窗、新增和删除 |
| 哪些开口以前调过？ | 历史制作，旧设计 → 旧制作稿 | R1.1、U1.11 缩小，可跳转到本次改动 |
| 相对新版，旧制作稿哪里多开或少开？ | 制作稿 → 新版 | 6 项差异，仅制作稿有 8.2145 mm²，仅新版有 5.7099 mm² |

没有制作稿时只生成第一组。**开口几何不能证明实物钢网可以复用。** 测试制作稿由项目构造，尚无打样或印刷结果。

[下载离线演示 HTML](https://raw.githubusercontent.com/Waystom/pcb-stencil-review/main/docs/demo.html) · [独立测试板](hardware/README.md) · [实测记录与边界](docs/validation.md) · [Apache-2.0](LICENSE)

![真实 EDA 导出叠图，A 到 B 包含分窗、缩小、两处移动、删除和新增](docs/preview.svg)

## 不安装软件，先复核一处开口

直接[打开报告](https://waystom.github.io/pcb-stencil-review/demo.html)，也可下载 [docs/demo.html](docs/demo.html) 在本地浏览。如果 GitHub 显示源码，请选 **Download raw file**。这个单文件包含图形、清单和复核功能，无需运行服务。输入来自自建测试板，旧制作稿是模拟数据。

1. 点 **分层复核**，选择 **U1.11**。拖动图形旋转视角，调节间距。点选有变化的开口可直接切换差异项。切到 **拉帘对照**，左右拖动分界线观察整窗变四窗。开口总面积从 31.2257 降至 22.8025 mm²，减少 26.975%。点 **在差集中定位** 回到该项。

   上下两层展示同一坐标系中的顶层锡膏开口。金色是基准侧，银色板上的孔是对比侧。拉帘和两张局部图采用相同基准和比例。没有板框时用示意边界。颜色、厚度和间距不代表实际材料或尺寸。

   选择[**对照图**](https://waystom.github.io/pcb-stencil-review/demo.html#proof)，在同一坐标和比例下查看两版开口和差集。用 **保存 PNG** 导出 1920 × 1080 的单项图片。图片包含输入名称、位号、轮廓、面积和对齐依据，不含复核备注。分享前请核对文件名及设计信息。

2. 点 **历史调整**。同一个焊盘在模拟制作稿中只缩小了 16.703%。点 **本次改动** 回到四窗，两个百分比都以旧设计为基准。
3. 切到 **制作稿 → 新版**，点 **U1.11**。差集里，琥珀色十字是仅制作稿开口的部分，薄荷色边缘是仅新版开口的部分。两者分别为 3.9801 和 0.7727 mm²。切换叠加、差集、单层时保留当前缩放和平移。
4. 填写复核备注，标为已复核。选择 **导出报告** 可保存带勾选状态和备注的离线 HTML、CSV 清单或完整 JSON。分享前请检查报告中的文件名、几何数据和备注。

## 用图形界面导入自己的设计

需要 Python 3.10 或更新版本。Linux 和 macOS 可在终端执行以下命令。

~~~sh
git clone https://github.com/Waystom/pcb-stencil-review.git
cd pcb-stencil-review
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
stencil-review-ui
~~~

Windows 可在项目目录使用 PowerShell 创建环境并直接调用环境内的命令。

~~~powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install .
.venv\Scripts\stencil-review-ui.exe
~~~

工作台只监听本机回环地址，浏览器自动打开。Linux 和 macOS 安装后也可运行 `./启动工作台.sh`。可选 `--port 18765 --no-browser` 指定端口并关闭自动打开。关闭服务按 Ctrl+C。

- **选择工程目录**。先保存两个版本，启动[嘉立创 EDA 专业版客户端](https://lceda.cn/page/download)，使用离线或半离线模式。分别选择直接包含 `.eprj3`、`pcb/` 和相应 `sch/` 的可信目录，例如 `hardware/A` 和 `hardware/B`。路径不在环境变量中时加 `--eda "/path/to/lceda-pro"`。本机验证平台为 Linux x64，专业版 4.1.140。
- **选择或拖入文件**。每版单独选一个 Gerber ZIP，或一起选 `.GTP`、板框 `.GKO` 和可选的 JSON 焊盘清单。例如选中 `stencil_review/fixtures/coupon-A` 对应的三份文件。图形界面限制单文件 16 MiB、总计 45 MiB、每版 256 个文件。
- **确认基准**。用共同板框或定位点求平移。没有基准时须核实同方向、同原点后再勾选确认。基准冲突会终止比较。手动确认不能覆盖冲突。
- **查看与记录**。滚轮缩放、拖动画布、点击开口定位。按 ↑ ↓ 切换条目，按 Esc 查看全板。可按位号、差异类型、未复核和历史关联筛选。切换对照组保留记录。重新导入、切换示例或刷新前请先导出。

## 用测试板验证

[Stencil Coupon](hardware/README.md) 是从空白工程建立的 38.10 × 25.40 mm 无源印刷测试板。板框右上角切角提供方向线索。下图为 B 版编辑器画布，红色是铜焊盘。上面的叠图展示单独导出的锡膏层。

![B 版 PCB 画布，左侧无源器件模拟焊盘，中间散热焊盘，右侧异形测试位](docs/coupon-B.png)

| 工作台示例 | 输入 | 手工设定与实测结果 |
| --- | --- | --- |
| 独立测试板 | A → B | 21 → 24 个开口，16 个不变，归并为 6 项差异。另列模拟制作稿 2 项 |
| 仅改丝印 | A → S | 21 个开口全部相同 |
| 仅改丝印＋模拟稿 | A → S，附模拟制作稿 | 设计差异为 0，制作稿与 S 仍有 2 项差异，仅 S 有 5.7431 mm² |
| 合窗验证 | B → A | U1.11 四窗合成一窗，R1 两个焊盘位移反向 |
| 异形开口（合成） | geometry-A → geometry-B | 6 → 9 个开口，5 项差异。等面积旋转六边形报改形，圆形闪绘改写为圆弧整圆保持不变 |

有嘉立创 EDA 客户端时运行 `python tools/verify_boards.py`，可从三套公开工程重新导出，复核板框、焊盘、开口、手工标注及工程文件是否保持原样。不使用 EDA 时也可复现所有内置示例。

## 命令行与自动验收

~~~sh
# 直接对比两个已保存的工程
stencil-review hardware/A/Stencil-Coupon-A.eprj3 hardware/B/Stencil-Coupon-B.eprj3 --out out/eda

# 同一组工程的公开导出文件，附带模拟制作稿
stencil-review stencil_review/fixtures/coupon-A.json stencil_review/fixtures/coupon-B.json --history stencil_review/fixtures/simulated-factory.json --out out/demo

# 其他可接受的输入
stencil-review old.zip new.zip --out out/zip
stencil-review old.GTP new.GTP --same-origin --out out/paste
~~~

命令行输出 `review.html`、`review.csv`（UTF-8 BOM）和 `review.json`（schema 3）。同名文件不会被覆盖。写入失败时清理本次已创建的报告。CSV 每行对应一个分组中的一项差异，不要把不同分组的面积相加。

**在自动检查中区分设计变化和制作稿差异**

~~~sh
# A → S 设计无变化，旧模拟稿与 S 仍有两处差异。输出三份报告后返回 1
stencil-review stencil_review/fixtures/coupon-A.json stencil_review/fixtures/coupon-S.json --history stencil_review/fixtures/simulated-factory.json --fail-on-production --out out/silk
~~~

正常完成返回 0。`--fail-on-change` 检查本次设计，`--fail-on-production` 直接检查旧制作稿与新版，后者需要 `--history`。指定的任一组存在差异时返回 1，报告仍保留。若将上例选项换为 `--fail-on-change` 并指定新输出目录，则返回 0。参数、输入、基准或导出失败返回 2。历史制作单独列出，详见[结果字段与验收表](docs/validation.md)。

### 四个可复现实例

以下为独立的[合成回归样例与清单格式](examples/README.md)。

| 用例 | 命令 | 预期 |
| --- | --- | --- |
| 光圈重编号、绘制倒序 | `stencil-review examples/base.json examples/renumbered.json --out out/same` | 30 个开口不变 |
| 原点偏移 | `stencil-review examples/base.json examples/rev-b.json --out out/revision` | 平移 (−10, −5) mm 后定位 5 项差异 |
| 定位冲突 | `stencil-review examples/base.json examples/conflict.json --out out/conflict` | 偏移矛盾 0.1 mm，退出码 2，停止出报告 |
| 历史制作 | `stencil-review examples/base.json examples/rev-b.json --history examples/factory-demo.json --out out/history` | 5 项改版，另列 2 项历史调整 |

## 适用范围

- 已保存的单 PCB、顶层锡膏、同向平移。ZIP 须有唯一 `.GTP`，可含唯一 `.GKO`。支持毫米正片、局部清除、常见光圈宏、圆弧和单闭合板框。尚未支持镜像、自动旋转、拼板、底层及完整 Gerber 指令集。[具体解析范围与计算方法](docs/validation.md#判定方法与限制)
- 没有焊盘表时，几何比较仍可用。无法可靠配对的移动会显示成待核的新增和删除。缺少制作稿时只比较设计。对称板框不能单独证明方向正确。
- 所有演示在软件中完成，未打样、加工钢网或实测印刷。**开口面积不等于实际锡膏转移量**。钢网能否复用请结合工艺要求人工确认。

## 开发

~~~sh
python -m pip install -e ".[dev]"
python -m pytest -q
ruff check stencil_review tests tools
ruff format --check stencil_review tests tools
python tools/build_demo.py
~~~

浏览器几何投影和对照图测试会调用本机的 Node.js，缺少 Node.js 时 pytest 跳过相关用例。使用工作台或阅读离线报告无需安装 Node.js。

`tools/build_demo.py` 从公开样例生成说明图及三份离线演示。欢迎在 [Issues](https://github.com/Waystom/pcb-stencil-review/issues) 提交已脱敏的最小反例。

[嘉立创 EDA 工具生态赛道](https://oshwhub.com/activities/ai-hardware-tool-ecosystem) · #嘉立创EDA AI生态热身赛
