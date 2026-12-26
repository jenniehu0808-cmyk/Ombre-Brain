# 伦敦雨夜

一条真实的伦敦街道，在 Blender 里，下着雨，一块一块地建。

第一块是 **Cecil Court**：查令十字路旁边的旧书店街，2026 年 12 月 25 日，20:58。

## 这条路

六站，1.1 公里，每一站接着上一站，共用同一套坐标，最后能一路走到底。

| | 站 | 距起点 | 状态 |
|---|---|---|---|
| 1 | Cecil Court，书店街 | 0 米 | 已点亮 |
| 2 | St Martin's Lane，剧院街；旁边藏着 Goodwin's Court | 107 米 | |
| 3 | St Martin-in-the-Fields，特拉法加广场 | 266 米 | |
| 4 | Villiers Street，下坡去河边 | 562 米 | |
| 5 | Golden Jubilee Bridge，走到河中间 | 745 米 | |
| 6 | Royal Festival Hall | 1114 米 | |

沿途所有楼的体块、泰晤士河和这条路线已经在 `data/context.json` 里，作为远景；轮到哪一块，就把哪一块做实。

想接着往下做，看 `BLOCKS.md`：每一站的地盘、时间、规矩和怎么开工都写在那里。

## 打开和修改

`.blend` 用 Blender 5.2 LTS 或更新的版本打开，按 `Z` 选 Rendered 就能看。

* **Shader Editor → 节点组 `RAIN CONTROL`**
  * `Wetness`：0 是干燥的夜晚，1 是湿透。整条街所有材质都听这一个旋钮。
  * `Ripples`：水洼里雨圈的强弱。
* **时间线**：拖动就会下雨，雨丝、水花、涟漪都是动的。
* **Outliner**：雨在 `RAIN`，圣诞装饰在 `CHRISTMAS`，藏起来的小东西在 `LITTLE THINGS`（先别看）。
* **View Layer → Light Groups**：每盏灯、每间店各是一组，可以分别调。
* 相机在 `CAMERAS`：选中一个，菜单 View → Cameras → Set Active Object as Camera。01 平视，02 低头，03 回头，04 Marchpane 的橱窗，05 抬头，06 航拍，07 和 08 是街两边摊平的长卷，09 煤气灯，10 蹲在水洼边上（主画面，每一站都有一张这样的），11 到 13 是三处特写。

从零重建：

```sh
blender -b --factory-startup -P src/build_block01.py -- --save cecil-court.blend
blender -b cecil-court.blend -P src/render_shot.py -- --shot 10 --out shot10 --spp 120 --ripples .18
BLENDER_DIR=/path/to/blender python tools/darkroom.py shot10 --set '*=5,swag_3=2.4,gas_2=3' --ground 1.6 --mist .1 --exposure .1
```

`render_shot.py` 把每盏灯渲成单独一层，`darkroom.py` 再把它们混起来，加上雨、雾和 AgX 色彩，所以调灯不用重渲。约定和工具见 `DEV.md`。

## 尺寸从哪来

店铺、招牌、立面和路面都量自有日期的照片（2005 到 2026）和 Google 街景（2016 年 3 月、2026 年 7 月），用已知尺寸互相校验。数据表在 `data/`。做法是看着照片重新建，没有拿照片当贴图。

哪些是真的、哪些是猜的，写在页面 `page/` 的倒数第二段。

## 许可和来源

* 地图数据 © OpenStreetMap contributors，[ODbL](https://www.openstreetmap.org/copyright)。
* `fonts/` 里的字体来自 Google Fonts，均为 SIL Open Font License 或 Apache License 2.0。
* 店名和招牌属于各自的店主，这里只是照着街道原样做出来，和他们没有关系。
