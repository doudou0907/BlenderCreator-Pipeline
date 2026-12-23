# 从安装到第一组四机位

[项目首页](../README.md) · [下载 ZIP](https://github.com/doudou0907/BlenderCreator-Pipeline/releases/download/v0.1.0/blendercreator_pipeline-0.1.0.zip) · [English](../README.en.md)

## 安装

1. 在 Blender 5.3 或更高版本打开 **编辑 → 偏好设置**，进入 **获取扩展**，从右上角菜单选择 **从磁盘安装**（Install from Disk）。
2. 选择 `blendercreator_pipeline-0.1.0.zip`，保持压缩状态。GitHub 自动生成的 Source code 压缩包只用于阅读或开发。
3. 确认扩展已启用。鼠标移到 3D 视图，按 **N**，选择 **BlenderCreator**。面板按钮使用英文。

## 第一次运行

在 **Output** 里选择可写目录，默认位于用户主目录下的 `BlenderCreator`。先保留默认设置，点击 **Try Watch Demo**。后台 Blender 在独立目录中构建机械怀表，不需要先保存当前场景。任务显示 **Complete** 后点击 **Open Output**。

| 文件 | 打开后看什么 |
| --- | --- |
| `HOROLOGY_WORKBENCH.blend` | 示例母版，包含表盘、台灯、放大镜和桌面布景 |
| `plan.json` | 主体集合、镜头轨迹和覆盖约束 |
| `Cam01.blend` 到 `Cam04.blend` | 用小键盘 0 进入相机视图，播放 1–1080 帧，比较四条 45 秒轨迹 |
| `verify_report.json` | 检查 `verified` 和 `consistency_4cam`，两者都应为 true |
| `preview_cycles/` | 勾选 **Render 16 Cycles frames** 后才会生成，每个机位抽取 F12、F314、F616、F1069 |
| `job.log` | 各阶段的 Blender 输出和失败原因 |

每次操作都会创建新文件夹。先确认输出，再自行清理旧任务。取消会保留已写入的文件。运行期间请保持 Blender 打开。

## 换成自己的场景

1. 给产品单独建一个集合，例如 `02_Hero_Product`。背景、墙体、灯和道具放在其他集合。命名包含 Hero 有助于规划器识别主体。
2. 设置活动相机，让它朝向产品。准备能覆盖相机运动范围的地面和背景。保存 .blend，确认贴图与外部引用可读。
3. 点击 **Check Intersections**，在该次任务目录查看 `clip_report.json`。优先处理 `critical_count`，再人工检查 `assembly_count` 中的同组件接触。几何检测无法判断产品的美术质量。
4. 保存修改后点 **Build 4 Cameras**。首次尝试建议关闭抽帧。工程通过重开校验后，再按需勾选 Cycles 抽帧并运行。检查和生成是两个独立操作。
5. 对照[四机位样张](cameras.md)检查构图，并按[美术审查手册](art-examples.md)回放检查遮挡、速度和闪烁。

## 排错

| 现象 | 建议 |
| --- | --- |
| 找不到侧栏 | 确认 Blender 版本、ZIP 文件名和扩展启用状态，在 3D 视图内按 N。 |
| Save your .blend before running | 工具读取磁盘上的工程。先保存最近的修改。 |
| Intersections found | 查看几何报告中的相交对象名，检查真实穿插与设计接触。 |
| set coverage 低于阈值 | 根据日志中的帧号核查布景边缘、相机朝向和主体集合，优先修正场景。 |
| 渲染慢或内存占用高 | 关闭可选抽帧先验证机位。大型项目需要预留四份工程和缓存空间。 |
| Failed | 打开本次的 job.log 找第一个报错。提交[问题反馈](https://github.com/doudou0907/BlenderCreator-Pipeline/issues/new/choose)前删除私有路径、密钥和客户信息。 |

已在 Windows、Blender 5.3.1 上验证安装、怀表示例、独立穿模检查、相机工程重开和 Cycles 抽帧。其他系统及任意自定义场景尚未全面验证。只打开可信来源的工程。
