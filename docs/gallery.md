# 六套产品场景与源文件

[返回首页](../README.md) · [安装扩展](quickstart.md) · [审图手册](art-examples.md)

## 01　精密机械

| 机械怀表 | 古董裁缝工坊 |
| :--- | :--- |
| [![机械怀表](images/02_showcase_horology_workbench.jpg)](images/02_showcase_horology_workbench.jpg) | [![古董裁缝工坊](images/05_tailor.jpg)](images/05_tailor.jpg) |
| 观察镜头推进时表盘刻度与机芯细节的变化。 [场景脚本](../examples/horology_workbench_atelier.py) | 用局部暖光突出缝纫机上的金饰、铸铁磨损与木纹。 [场景脚本](../examples/antique_tailor_atelier.py) |

## 02　美妆静物

| 日光精华瓶 | 琥珀香水 |
| :--- | :--- |
| [![日光精华瓶](images/03_showcase_luxury_cosmetics.jpg)](images/03_showcase_luxury_cosmetics.jpg) | [![琥珀香水](images/06_noir.jpg)](images/06_noir.jpg) |
| 用拱廊、石材和侧光衬托透明瓶身与金属滴管。 [场景脚本](../examples/luxury_cosmetics_atelier.py) | 通过背光屏风分离深色瓶身、琥珀色液体与背景。 [场景脚本](../examples/noir_parfum_atelier.py) |

## 03　汽车

| Ferrari 296 GTB 展厅 | AMG GT3 维修区 |
| :--- | :--- |
| [![Ferrari 296 GTB 展厅](images/04_showcase_hypercar_showroom.jpg)](images/04_showcase_hypercar_showroom.jpg) | [![AMG GT3 维修区](images/07_gt3.jpg)](images/07_gt3.jpg) |
| 用车身轮廓光和地面反射勾勒曲面。 [场景脚本](../examples/hypercar_showroom_atelier.py) | 用顶灯和侧向光带呈现金属车漆与湿地反射。 [场景脚本](../examples/gt3_motorsport_paddock.py) |

<a id="comparison"></a>
## 一张图为什么会被退回

裁缝工坊要展示缝纫机的铸铁质感和金饰。早期预览中，桌面反光占据了大块前景。最终选片让机身成为画面最醒目的部分，同时保留木纹和工具细节。

| 早期预览 · 桌面亮区分散注意力 | 首页选片 · 局部暖光突出机身 |
| --- | --- |
| [![早期预览](images/lighting/tailor-review.png)](images/lighting/tailor-review.png) | [![暗调聚光](images/05_tailor.jpg)](images/05_tailor.jpg) |

**验收顺序**　先排除穿模、贴图丢失、严重遮挡和镜头穿帮，再检查构图、灯光、材质、场景搭配、色彩与运镜。模型问题退回建模，布光和道具问题退回组装，仅在特定机位出现的问题优先检查相机轨迹。

[六组实图 · 18 条审图示例](art-examples.md) · [评分标准与自动退回条件](art-review.md)
