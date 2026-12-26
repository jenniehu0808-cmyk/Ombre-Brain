# 分区表：六站，一站一个窗

同一条路、同一个晚上、同一场雨。每个窗只做一站，做完能严丝合缝接起来。

| 区 | 地方 | 时间 | 状态 | 地盘（x0, y0, x1, y1） |
|---|---|---|---|---|
| 01 | Cecil Court | 20:58 | 建模完成，正式渲染中 | (-47, -4, 45, 4)，外加两头街角 |
| 02 | St Martin's Lane | 21:01 | 可以认领 | (44, -150, 62, 50) |
| 03 | St Martin-in-the-Fields 和特拉法加广场 | 21:04 | 可以认领，最重 | (-75, -345, 112, -150) |
| 04 | Villiers Street | 21:09 | 可以认领 | (105, -425, 330, -225) |
| 05 | Golden Jubilee Bridge | 21:14 | 可以认领，最轻、最出效果 | (330, -600, 660, -385) |
| 06 | Royal Festival Hall | 21:22 | 留给 01 号窗 | (640, -680, 860, -480) |

坐标单位是米，全部用 **court frame**：原点在 Cecil Court 正中，x 沿巷子向东，y 向北，z 从路面往上。x 轴比正东偏北 3.4 度，`layout.from_map(x, y)` 负责换算。楼的轮廓、高度估计、河、树和路线都在 `data/context.json`，已经是这个坐标系。

## 开工（每个新窗都从这里开始）

1. 取地基。它不在 main 上：

   ```sh
   git fetch origin claude/jolly-hypatia-ntdhml && git merge --no-edit FETCH_HEAD
   ```

2. 装工具（放在仓库外面）：

   ```sh
   curl -LO https://download.blender.org/release/Blender5.2/blender-5.2.6-linux-x64.tar.xz && tar xf blender-5.2.6-linux-x64.tar.xz
   python3 -m venv venv && venv/bin/pip install numpy opencv-python-headless OpenEXR opencolorio pillow shapely pyproj
   ```

   环境变量：`LRN_CACHE` 指向一个能写的目录（烘好的雨滴和涟漪纹理存在那里），`BLENDER_DIR` 指向解压出来的 Blender。

3. 读 `DEV.md`（建模约定），再读 `src/blkNN/__init__.py`（自己这一站的地盘、月亮、雨和起始机位）。

4. 建和看：

   ```sh
   blender -b --factory-startup -P src/build_block.py -- --block 02 --save 02.blend --shot 01 --out a.png --scale .4 --spp 32
   ```

## 每一站做什么

**02 St Martin's Lane。** 出巷口往南，两边是剧院。London Coliseum（东侧，塔顶的地球 76.5, -88.5）、Duke of York's Theatre（西侧，紧挨 Cecil Court 南边）、Noël Coward Theatre（西侧，23 到 43, 43 附近）、The Salisbury 酒馆（30, 21）、The Chandos（61, -131）。东侧 y -10 到 -30 之间有一条窄缝通 Goodwin's Court，煤气灯和弧形橱窗，值得单独一个机位。`lrn/corners.py` 已经有一版对街立面（y -45 到 45）和四盏路灯，可以沿用，也可以重做；重做的话在 NOTES.md 里写明，由 01 号窗摘掉旧的。

**03 St Martin-in-the-Fields 和特拉法加广场。** 教堂门廊朝西，尖塔在 (40, -206)。纳尔逊柱、喷泉、国家美术馆东翼、南非大厦、十二月的挪威圣诞树。面积最大，先做教堂门廊和它对着的那半边广场，远处可以粗。

**04 Villiers Street。** 从 Strand 口的 (214, -262) 下坡到河边。Charing Cross 车站侧墙、小店招牌、Gordon's Wine Bar (290, -322)、York Water Gate (319, -299)、堤岸花园。这条路有坡度，`context.py` 里的地面是平的，自己铺。

**05 Golden Jubilee Bridge。** 桥轴从 (368, -426) 到 (642, -574)，方向 (.880, -.474)，桥面 z 8.8。两座白色步行桥夹着 Hungerford 铁路桥，`context.bridge()` 有一个只有轮廓的版本，做实的时候替换它。重点是桥面、白色桥塔和拉索、下面的河、雨落进水里、远处的 London Eye 和圣保罗。

**06 Royal Festival Hall。** 终点。

## 规矩

1. **只动自己的文件夹** `src/blkNN/`、`data/blkNN/`、`blocks/NN-名字/`。`src/lrn/`、`tools/`、别的区和页面都归 01 号窗。要改公共代码，写进 `blocks/NN-名字/NOTES.md`，由 01 号窗合。
2. **先找料，再动手。** 街景、有日期的照片、地图、官方资料。尺寸写明是量的还是猜的，和日期一起记进 NOTES.md。照片只用来看，不当贴图。
3. **同一个晚上。** 2026 年 12 月 25 日，下雨，路上没有人。地铁和公交都停，酒馆和剧院关门，出租车可以有一两辆。月亮的位置已经写在 `__init__.py` 里。
4. **别太整齐。** 角度差一两度，间距差几毫米，灯有一盏不亮。
5. **材质和雨用现成的**：`lrn.mats`、`lrn.rain`、`lrn.core`、`lrn.goods`、`lrn.lamps`。湿不湿听全局节点组 `RAIN CONTROL`。
6. **每一站有一张蹲下来拍的。** 找一处最像样的水洼，相机离水面 15 厘米左右，22 毫米镜头，地平线放在画面中间偏上，整条街在水里再出现一次。这是六站共用的签名，网页的主画面也用它。参照 `lrn/light.py` 里的 10 号机位：先量好水洼在哪，再决定人蹲在哪。渲的时候加 `--ripples .18`，会动的雨圈由暗房和网页来画。
7. **灯要能单独开关**：每盏灯叫 `L 名字`，发光物体写上 `ob['light'] = '组名'`，一站 8 到 24 组，这样能接进点灯的网页和短片。
8. **控制体积**：重复的东西用实例，单个 `.blend` 不超过 90 MB。
9. **拿渲染图对着真照片挑错**，改完再交。
10. **仓库是公开的**：代码、注释、文件名、提交信息里不写任何人的私事。真电话号码换成 020 7946 0xxx。
11. **推到自己那个窗的分支**，不开 PR，不强推。推完在 NOTES.md 第一行写「可以合」，01 号窗来收。
