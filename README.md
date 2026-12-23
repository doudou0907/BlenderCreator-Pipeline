# BlenderCreator Pipeline

**一套产品场景，四条 45 秒运镜。** 在 Blender 侧栏检查穿模、规划相机轨迹、生成独立工程，按需渲染 16 张关键帧。

[![Blender 5.3+](https://img.shields.io/badge/Blender-5.3%2B-e87d0d)](docs/quickstart.md) [![Release](https://img.shields.io/badge/Preview-v0.1.0-397cca)](https://github.com/doudou0907/BlenderCreator-Pipeline/releases/tag/v0.1.0) [![MIT](https://img.shields.io/badge/License-MIT-52616b)](LICENSE)　[English](README.en.md)

**[下载 Blender 扩展 ZIP](https://github.com/doudou0907/BlenderCreator-Pipeline/releases/download/v0.1.0/blendercreator_pipeline-0.1.0.zip)**　·　[安装与排错](docs/quickstart.md)　·　[场景图册](docs/gallery.md)　·　[美术审查](docs/art-examples.md)　·　[命令行与架构](docs/pipeline.md)

| 45 秒一镜到底运镜实录（Cycles OptiX） | Blender 5.3 侧栏插件实机界面 |
| :---: | :---: |
| [![45 秒一镜到底运镜实录](docs/images/demo_multicam.gif)](docs/cameras.md) | [![Blender 5.3 BlenderCreator 侧栏实机界面](docs/images/blender_addon_panel.jpg)](docs/images/blender_addon_panel.jpg) |

| 建立环境 · F12 | 推近机芯 · F616 | 回到全景 · F1069 |
| :---: | :---: | :---: |
| [![怀表全景](docs/images/frames/horology-1-1.jpg)](docs/images/frames/horology-1-1.jpg) | [![机芯特写](docs/images/frames/horology-1-3.jpg)](docs/images/frames/horology-1-3.jpg) | [![收尾构图](docs/images/frames/horology-1-4.jpg)](docs/images/frames/horology-1-4.jpg) |

同一台相机沿连续轨迹运动。把布景、材质和灯光固定下来，就能单独比较相机运动带来的构图变化。[查看全部 6 套场景的 96 张多机位关键帧 →](docs/cameras.md)

## 第一次使用

1. 下载上方 ZIP。在 Blender 的 **编辑 → 偏好设置 → 获取扩展** 右上角菜单选择 **从磁盘安装**。
2. 回到 3D 视图，按 **N → BlenderCreator → Try Watch Demo**。示例在本地生成，无需 API Key。
3. 显示 **Complete** 后点 **Open Output**。打开 `Cam01.blend` 至 `Cam04.blend`，按小键盘 0 查看相机，播放时间轴。

| 侧栏操作 | 结果 |
| --- | --- |
| **Check Intersections** | 检查已保存场景中的网格相交，输出问题对象清单。 |
| **Build 4 Cameras** | 读取已保存的场景，生成四套相机工程并逐一重开校验。 |
| **Render 16 Cycles frames** | 勾选后额外渲染每个机位的四个时间点，方便横向比较。 |

每个任务写入独立文件夹，保留日志和报告。已在 Windows 的 Blender 5.3.1 上验证。自定义场景需要活动相机、可识别的主体和足够的布景范围。[准备自己的场景 →](docs/quickstart.md)

## 六个场景，三种审查重点

| 精密机械 · 结构 | 美妆静物 · 材质 | 汽车 · 反射 |
| :---: | :---: | :---: |
| [![怀表](docs/images/02_showcase_horology_workbench.jpg)](docs/art-examples.md#watch) | [![精华瓶](docs/images/03_showcase_luxury_cosmetics.jpg)](docs/art-examples.md#serum) | [![跑车展厅](docs/images/04_showcase_hypercar_showroom.jpg)](docs/art-examples.md#paint) |
| [![古董裁缝工坊](docs/images/05_tailor.jpg)](docs/art-examples.md#tailor) | [![琥珀香水](docs/images/06_noir.jpg)](docs/art-examples.md#noir) | [![GT3 维修区](docs/images/07_gt3.jpg)](docs/art-examples.md#paint) |
| 特写可以裁掉哪些结构？ | 玻璃怎样与金属区分？ | 反光是否掩盖车身曲面？ |

点击图片查看判断依据。怀表示例随扩展提供，其余场景可在[图册中查看源码](docs/gallery.md)。[对比 12 种布光 →](docs/lighting.md)

## 为什么需要独立审图

工程可以正常打开，画面也可能需要返工。裁缝工坊的早期预览里，桌面反光把视线从机身引开。调整灯位后，铸铁磨损和金饰成了视觉重点。[查看前后对照](docs/gallery.md#comparison) · [18 条返工示例 →](docs/art-examples.md)

| 使用范围 | 包含内容 |
| --- | --- |
| **本地扩展** | 场景示例、几何检查、四机位生成、重开验证与抽帧。 |
| **[生产管线源码](docs/pipeline.md)** | 提供视觉审核、任务领取、返工和存储模块。完整五智能体协作依赖外部编排与服务。 |
| **[美术验收规范](docs/art-review.md)** | 商业样片人工评分、退回条件与复检方法。现有动画审核程序另用十分制。 |

## 开发与反馈

[构建和测试](CONTRIBUTING.md)　·　[更新记录](CHANGELOG.md)　·　[反馈问题](https://github.com/doudou0907/BlenderCreator-Pipeline/issues/new/choose)　·　[MIT 许可](LICENSE)

代码采用 MIT 许可。第三方模型、贴图与品牌标识遵循各自授权。
