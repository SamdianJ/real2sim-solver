# C10 · Stone 双腕撑开折叠纸托并装入六盒

技术报告 v1.1.0 · [English](REPORT.en.md) · [JSON Schema](case.zh.schema.json) · [结构化记录](case.zh.json) · [案例目录](../../README.zh.md)

## 结论与适用范围

当前训练环境使用 MuJoCo 4.1.0。原始影片和参数扫描保留 3.17.0 时钟。性能与误差见[4.1 迁移与 Newton / MJWarp GPU 报告](../../runners/stone/GPU.zh.md)。

归档运行包默认使用 sat_bidir。补充实验的 sat_edges_ridge_grouped 使用另一份实现，详见[跨团队验收报告](ACCEPTANCE.zh.md)。

**专项验证**　MuJoCo 4.1.0 与 Newton / MJWarp 均能以被动斜折翼和接触反力撑开纸托并完成六盒交接。GPU 训练版含局部接触修正。

**关键证据**　两条相关成功参考与三条失败示范在 4.1 的 CPU 和 GPU 上各复核一次。冻结开盘策略在相同留出起点上由 3.17 的 60/64 变为 4.1 的 59/64。

**当前限制**　缺实物刀模和测力，末态盒顶展开不足，搭桥压量接近上限。GPU 单精度在相切接触处仍有不确定性。

**首个补测**　拆一只托复核斜折与胶线，同步测双侧折角、撑开力和卸载残余。

> 实物确认 inconclusive，实物样本 0，RL tested。

## 1 任务

先从叠盘抽出最上层折托，搬到工作区。两腕从内侧撑开短端，观察四角解叠、长边先立起及撤手回弹。依次移入五盒，拨开缝隙后斜插第六盒。整理成排并撤手，六盒须在托内自立。

**初态**　桌面为 z=0，x 向右，y 远离操作者。左侧 11 层折托，右侧两排各 5 盒。重力沉降 0.48 s 后计时。五条参考共用种子 0 和同一初始位姿。主片为 success，另有同源时序拟合 paced 和三条失败示范。盒号从 0 起算，成功次序为 0、5、1、6、2、7。

**边界与驱动**　每腕驱动三平移、三转动及一个夹距。25 Hz 下只输入双腕增量。指距、接触力、托盘角度和盒位姿由积分得到。手臂可达性用代理几何检查，片中白色臂仅为示意。200 s 超时。所有纸托及商品盒根部均自由，桌面有边界，重力沿 −z。

![原仿真关键帧](../../evidence/video/C10.jpg)

[原片](../../evidence/video/C10.mp4) · [帧时钟表](../../evidence/stone/success-clock.csv) · 159.2 s · 12.5 fps · 仓库内成片

主片取自 success。12.5 fps 共 1,990 帧，帧 i 对应控制步 min(2i,3977)。沉降后为 0 s，成片末帧 159.12 s 对应仿真 159.08 s。

[中文阶段字幕](../../evidence/video/C10.zh.vtt) · [英文阶段字幕](../../evidence/video/C10.en.vtt)

## 2 实体和状态

| 实体与状态 | 归类 | 标准件、图纸、材料和未知量 |
| --- | --- | --- |
| **双腕与两套夹爪**<br>腕位姿、速度、驱动杆角、实际指距与力矩 | 刚体铰链／关节 | **建模**　2F-85 为候选标准件 公开连杆网格与重建的腕部范围，夹距上限 85 mm<br>**物理**　刚性连杆、限矩闭链<br>**待查**　实机型号、整臂关节轨迹和传动间隙 |
| **四片指垫**<br>法向力、滑移及接触斑 | 3D 可变形体（四面体） | **建模**　依附指爪的易损件 约 37.5 × 22 × 8 mm，未取得实物图纸<br>**物理**　推测弹性防滑层，仿真用有限垫面和软接触近似<br>**待查**　胶层纹理、磨损和压力分布，未离散四面体 |
| **目标纸托和主折痕**<br>自由位姿、四折角、净开口与托底反力 | 2D 可变形体（壳） | **建模**　非标模切纸托 折轴间距 450 × 250 mm，高 52 mm，壁厚 3 mm，底厚 4 mm，均为先验<br>**物理**　印刷纸板，刚性底板与被动折轴<br>**待查**　刀模、纸纹、含水率和底板翘曲 |
| **四角斜折翼**<br>斜折角、接缝拉伸与自接触 | 2D 可变形体（壳） | **建模**　与纸托相连的角片 腕视角可见角片，选用 1.5 mm 厚三角翼<br>**物理**　同纸折叠，以弹性接缝传力<br>**待查**　胶线、锁舌位置和剥离强度 |
| **两条长侧壁**<br>局部转角、中点弦距和卸载残余 | 2D 可变形体（壳） | **建模**　同一纸托的一部分 每侧下部 24% 连续，上部 6 格、13 个有质量的碰撞三角面<br>**物理**　根部回弹及相邻折面间的弹性弯曲<br>**待查**　局部屈曲与不可逆压痕 |
| **下方 10 个备用折托**<br>沉降、跟随和相对滑移 | 2D 可变形体（壳） | **建模**　同类叠放件 按视频估层数，每个简化为四折轴<br>**物理**　纸板间摩擦接触<br>**待查**　实物预压、厚度散差与层间压密 |
| **10 个带载商品盒**<br>位姿、倾角、上下侧压量与交接历史 | 2D 可变形体（壳） | **建模**　商品规格待核 候选外形 78.74 × 238.76 × 344.17 mm，单盒 0.84 kg<br>**物理**　纸壳与内容物合并惯量，四个被动滑面近似侧压<br>**待查**　装载状态、质心、压溃和内袋移动 |
| **工作台和近沿**<br>支撑力、力矩和越边距离 | 纯刚体 | **建模**　固定夹具 1.8 × 0.736 m，近沿 y=−0.350 m<br>**物理**　假设刚性表面和干摩擦<br>**待查**　平整度、表面涂层和实际摩擦 |

## 3 物理过程与响应

**动作、受力与响应**　抽盘时，层间摩擦决定下层是否跟随。两垫外推短端，角部拉力带起长边。长边受压时中点弯出，撤载后回弹。装盒时双垫摩擦承担重力，托底逐渐接管。六盒名义总厚 472.44 mm，直立内宽约 447 mm，25.44 mm 差值依赖尺寸假设。末盒插入要求侧壁外弯、邻盒转动及盒侧压缩。失抓后支撑位置决定倾倒、搭桥或越沿。

**建模方式**　旧版四板用相邻折角差弹簧耦合，容易同步翻起。新版让梯形短板通过斜折翼和零原长弹性接缝传力，刚度 1800 N/m、阻尼 0.55 N·s/m，约 1.2 mm 后被动限伸。主折角以两稳态中点为零，记偏角 u、半间距 h，势能 V=k(u²−h²)²/(4h²)，另加黏性阻尼、干摩擦和过折回弹。长边上部用离散折面与板内连接，约 0.9 mm 后限伸。盒侧上下行程 16.5/11 mm，刚度 2200/1700 N/m，阻尼 9/12 N·s/m。

**范围外的影响**　实体分类描述实物的主导响应。求解采用降阶折面、折轴和接触。底板可整体滑移和转动，自身不弯曲。未建模纸纹、塑性折损、湿度、胶接破坏、盒内重排、垫层老化和整臂伺服延时。不能据此判定无损或长期蠕变。

### 求解器改造建议

| 层级 | 位置 | 拟修改内容 | 回归要求 |
| --- | --- | --- | --- |
| 配置 · 已实现 | 折角、壁面弯曲与双垫摩擦 | 保留原生 Newton 求解、椭圆摩擦锥和 implicitfast 积分。用板内接缝和被动折轴替代相邻角同步，控制频率 25 Hz，标称步长 0.5 ms。 | 复验 38 项板面工况、四条主轨七档步长、双侧功和六盒交接。禁止为某一轨单独改摩擦。 |
| 外部适配 · 已诊断 | 高速碰撞和接缝峰值 | hold2 每个控制窗采样速度。当单步估计位移大于板厚 1/8，全系统切至 0.25 ms。连续三个低速窗后恢复，保持腕目标和门限。 | 核对相同动作的接缝、冲量、事件及额外子步数。公布的转移仍采用固定步长。 |
| 内核 · 条件建议 | 有记忆的折损和各向异性 | 先用循环加载排除几何和单值弹性误差。若存在不可逆残余角，先试带历史变量的被动本构。只有现有接口无法稳定积分时才评估内核扩展。 | 同试片核对回线面积、残余角、卸载功和网格收敛，再回归三种失败及干预对照。 |
| 数值验证 · 已复算 | 稀疏消元漏填充或错误提前停止 | 八个任务初态重建椭圆锥反力和 Hessian。跳过分解前独立核对步长、改善量和梯度。 | 逐次验证 23,851 次停止决策。用双精度重解 320 个方向，最大范数向后误差 1.88e-09。 |
| 外部适配 · 已验证 | 多项式刚度与腕传感器 | 布局由内存副本导入 Newton。校验映射后使用原始 MJCF 编译物积分，保留全部物理几何。 | 逐项核对 28 组参数、关节顺序、4 个传感器和 78 个显式接触对。 |
| CUDA 内核 · 已验证 | 牛顿方向与凸体退化接触 | 每次前向重建雅可比支撑图，每次迭代重算数值。原生碰撞和局部修正版分别计时与判定。 | 对照稠密解、17 个冻结姿态与 170 组微移。检查每个子步的交接、外力和冲量。 |
| 接触 · 已复核 | 搬运失夹和探索时的反向法向 | 以实时几何筛查反向见证点。对小凸网格从多个初始方向重搜，保留原有接触容差、双垫门槛和落座要求。 | 旧批次 97 个失夹姿态，早期修正通过 26 个，现版通过 97 个和 970 次微移。另复核两个探索姿态及 20 次微移。 |
| 接触 · 已复核 | 相邻纸盒异常深穿透 | 小凸网格的原始深度超过几何投影上界时，独立复核面法向与棱边叉积。只接受与几何相符的重搜结果。保留 1.6 mm 拒绝线。 | 三次异常在原始 EPA 下约为 6.89 mm，双精度几何为 3.70 至 4.74 µm。三种配置各测 45 个姿态，另三种实验配置各测 117 个。六个真实超限姿态的接触行完整保留。 |
| 多世界 · 已复核 | 重复发射空线程块与凸体分支发散 | 每个物理子步从约束重新构图，保留全部填充。粗筛按最多 32 个世界分组。 | 33 和 64 个世界各取三类初态，与原生 NXN 逐项比候选和接触行。整盘按所有世界逐一验收。 |
| 接触 · 拒绝重放 | 训练中出现穿透误报和反向法向 | 先在完整场景复现拒绝。独立分离轴确认相交后，重新初始化 GJK/EPA。保留坐标系、压入量和受力检查。 | 两组共 50 个姿态。深度组裁剪后接触与原生一致，反向组原始姿态法向点积从 -0.999987 变为 1.000000。仅验证局部碰撞。 |
| 接触 · 深度低估 | 薄网格近平行接触的 EPA 结果偏浅 | 对穿透高估和低估执行相同的分离轴与二次搜索检查，另将所有裁剪点与 CPU 逐点配对，独立检查理想凸表面。 | 重放 learn14 的两条拒绝记录。四点接触的 CPU 和 GPU 最大位置差为 0.036 µm。理想表面残差分别为 20.67 与 20.66 µm，均未通过 2 µm 检查。 |

## 4 交互阶段与力

| 阶段与源时钟 | 动作 | 交互力 | 预期响应与读数 |
| --- | --- | --- | --- |
| **抽出顶托**<br>0–6.68 s | 左腕勾住近边向近沿拉 | 左垫向 −y 牵引，下层提供法向支撑和反向摩擦 | 上盘露边，下层留在原位附近<br>带载抽出 97.1 mm，最近备用盘峰移 0.35 mm |
| **悬提落桌**<br>6.68–18.28 s | 夹紧边缘，抬起、转向、放下 | 双垫切向力抗重力，落桌后转为桌面法向力 | 自由托离堆后平放<br>带载搬运约 0.613 m，持续悬提支撑 2.48 s |
| **双腕撑开**<br>18.28–23.24 s | 两手伸入，沿弧线向外推短端 | 两短端承受反向水平推力，折翼受拉并带动长边 | 长边先立起，短端随后越过势垒<br>审计记录同时加载 2.512 s，主折角均值差峰值 26.37° |
| **压长边并卸载**<br>23.24–39.6 s | 从内侧压长边中段后撤回 | 外向垫力与根部回弹力矩相抗 | 中部鼓出再收回，空盘自持<br>两侧峰值弦距 12.40/12.41 mm，空盘无手自持最长 10.8 s |
| **首盒交接**<br>39.6–55 s | 夹起首盒，入托再松指 | 双垫向上摩擦力转交托底，横向反力拖动纸托 | 盒站稳且托盘允许滑动<br>44.46 s 提离，53.21 s 交接，盘移约 44.5 mm |
| **连续装四盒**<br>55–124.88 s | 两排交替取盒，逐只卸载 | 垫面承载、邻盒侧压和托底向上支撑 | 已有盒保持直立，累计五次交接<br>新增交接时刻为 69.31、90.26、103.41、123.28 s |
| **拨缝**<br>124.88–130.4 s | 左手推前两盒上部 | 横推产生绕底角的力矩，重力和摩擦限制转动 | 上缘净空扩大，可在卸力后回闭<br>名义上缘间距由 38.51 增至 135.57 mm，未扣局部压缩 |
| **末盒斜插**<br>130.4–148.24 s | 右手提起第六盒，倾斜对准缝隙后下降 | 邻盒和托边挤压盒侧，切向摩擦阻碍下滑 | 入口受压，重量平滑转交托底<br>135.34 s 提离，145.23 s 完成第六次交接 |
| **整理撤手**<br>148.24–159.08 s | 整理成排，手爪退出后保持 | 重力经六盒和托底传给桌面 | 库存稳定，托内六盒紧排自立<br>末 0.8 s 手部零接触，桌面平均承托 50.695 N |

## 5 标定与拒绝条件

| 参数与单位 | 先验与待解释响应 | 视频约束 | 补充激励 | 拒绝条件 |
| --- | --- | --- | --- | --- |
| **叠层摩擦和预压**<br>1, N | 层间系数 0.48 为初猜，未测预压<br>抽盘起滑、下层跟随 | 标记相对位移可见，预压与摩擦耦合 | 称重后分预载抽拉，留出一个层数 | 留出组的起滑趋势或跟随方向相反 |
| **垫面摩擦和夹力**<br>1, N | 指垫系数 0.90，实际法向力未知<br>夹起、在手滑移、失触 | 可量指距和相对位移，质量和摩擦不可分 | 测空载开口，在不同已知重量下缓慢减夹力 | 同一夹力曲线不能解释独立载荷的起滑顺序 |
| **主折痕刚度与损耗**<br>N·m/rad, N·m | 短端 k=0.15，长边乘 0.52，干摩擦参数 0.012<br>越势垒、回折和自持 | 可见回弹，无法从角速度单独识别折矩 | 同纸试片多速往复加载并记录残余角 | 同角同速的力矩随历史系统漂移 |
| **角片形状与接缝刚度**<br>mm, N/m | 角片 1.5 mm，连接 1800 N/m 为结构假设<br>短端带起长边的相位差 | 蓝带余量约束展开顺序，遮挡和腕姿影响宽度 | 拆托量刀模与胶线，跟踪两端角点并测力 | 无对应传力结构，或先后关系只能靠穿透获得 |
| **长边弯曲与残余量**<br>N, mm | 六格折面离散，材料刚度待测<br>中点弦距随载荷变化 | 单视角混合透视和真实弯曲 | 固定底板，做中点及偏心加载，双目量卸载曲线 | 细化后挠曲不收敛或实测回弹反向 |
| **桌面摩擦与托盘质量**<br>1, kg | 桌面系数 0.44，托底 0.085 kg 为先验<br>首盒落入时盘的滑移和偏航 | 已知标记尺度可估位移，接触冲量未知 | 分测空托拖动、盒底滑动与首盒交接 | 必须随动作阶段切换摩擦参数 |
| **盒厚、重量和侧压曲线**<br>mm, kg, N/m | 候选盒宽 78.74 mm，质量 0.84 kg，上下刚度 2200/1700 N/m<br>拨缝、斜插力和回闭 | 可量上缘间距，难分局部侧压和整体倾斜 | 称重并压测上下段，留出一组倾斜插入角 | 依赖超行程、深穿透或隐藏支撑才能入托 |
| **撤手后漂移**<br>mm, s | 0.8 s 为计分窗，另观察 30 s<br>慢回弹和迟发失稳 | 镜头时长限制漂移估计 | 延长拍摄，同步测托底法向力 | 撤手即失稳或底部长期悬空 |
| **失触与二次支撑**<br>s, N | 仿真接触史和桌沿几何<br>翻倒、横搭、越沿自由飞行 | 可见前后顺序，遮挡期无法识别支撑力 | 用低位接料保护，同步拍摄并记录腕力及桌面反力 | 越界早于事件，搭桥无持续支撑，或空中仍有接触力 |

### 建议采集信号

下限用于规划采集。现场需依据传感器带宽、抗混叠和同步试验确定实际采样率。

| 信号 | 单位 | 建议最低 Hz | 仪器 | 方向与计算口径 |
| --- | --- | --- | --- | --- |
| 抽盘位移<br>`draw_y` | mm | 120 | 顶视标记和标尺 | 上盘相对下一层向近沿的位移取正 |
| 右夹距<br>`gap_r` | mm | 250 | 指端编码器与量块 | 实测垫面间距，张开为正，与控制目标分开记录 |
| 单垫法向力<br>`pad_n` | N | 1000 | 薄型测力片 | 每片垫压向物体为正，分别记录左右和两指 |
| 腕部竖向力<br>`wrist_fz` | N | 1000 | 双腕六轴力传感器 | 换算至世界系并扣工具自重，手对物体向上取正 |
| 主折角<br>`fold_q` | deg | 240 | 双目角标 | 各面相对内折平面为 0°，向上为正，直立 90° |
| 折痕力矩<br>`fold_m` | N·m | 1000 | 转矩台和角编码器 | 扣除夹具重力矩，促使展开为正 |
| 短端消退时差<br>`lag` | s | 60 | 同步腕部 RGB | 各带连续至少 0.12 s 低于或等于基线 20% 的首时刻，取短减长，缺失标删失 |
| 长边中点弦距<br>`bow` | mm | 240 | 双目跟踪三点 | 在托盘系投影，中点偏离两端连线向外为正 |
| 盒侧压量<br>`compression` | mm | 500 | 压板位移计 | 上、下两段分别用未加载宽度减当前宽度 |
| 托底支撑力<br>`deck_fz` | N | 1000 | 分区力台 | 竖向反力向上为正，扣空托载荷并与双垫时钟同步 |
| 盒体倾角<br>`tilt` | deg | 240 | 同步多视角标记 | 盒轴与世界竖直向上夹角，直立为零 |
| 越沿距离<br>`edge_y` | mm | 240 | 侧视高速相机 | 近沿 y 减盒心 y，正值表示盒心已越沿 |

## 6 任务验收

### 6.1 任务可行性

同一初态连续积分，抽盘带载位移须超过 50 mm，双侧对向加载至少 40 ms，空托离手自持至少 160 ms。每盒须夹持、提离并搬运，交接时托底承重至少达自重 30% 且双垫仍接触至少 8 ms。末态六盒处于变形后的下部轮廓内，底隙小于 1.5 mm，支撑大于自重 45%，倾角小于 4°，主折角距直立小于 8°。再核朝向、紧排、低速、库存、托底平放和撤手，连续 20 步通过。

### 6.2 物理 VVUQ 与动力学

| 维度 | 检验方法 |
| --- | --- |
| 验证 · Verification | 3.17 归档中，从归一化动作重跑五条参考，校对 15,301 个转移，再用独立加载的 XML 从头积分。四条主轨在 0.25、0.3125、0.4、0.5 ms 下共 16 次保持机理。相对标称轨迹，掉落盒心最大偏差 47.01 mm。1 ms 时四条均越界。38 项局部试验含 5 项越界，0.5 ms 下长边由 6 细化到 12 格，压弯峰值约 12.38–12.46 mm。4.1 CPU 的 15,302 步独立重算完全一致。GPU 双计分逐步核对，另以双精度几何检查退化接触。另从真实约束行重建方程，核验  320 个牛顿方向并逐次检查 23,851 次停止决策。 |
| 确认 · Validation | 实拍只支持部分响应。模板左腕长边蓝带降至初值 20% 时，短边剩余比例为实拍 75%、旧版 0%、新版 78.3%。短边滞后时间分别为 0.90、0、1.76 s。另 97 段中双腕均可测的 38 段全部长边在先。12 段留出末态的盒顶跨度与盘沿跨度比为 1.119–1.276，仿真 1.025 低于该区间。缺实物测力、独立签核及可公开原片，实物确认未定。 |
| 不确定性量化 · Uncertainty Quantification | 3.17 归档中，项目以 Uncertainty Qualification 界定适用范围。16 个种子共享配对初态和参数，在假设的 ±1% 与 ±8% 扰动下做 96 次试验，73 次机理相符，2 次有效但结果不同，21 次越界。±1% 同测固定动作与反馈，±8% 只测反馈。保留全部分母，未估计真实生产概率。4.1 GPU 重复首盒交接，原生碰撞优化版 19/20，修正版 20/20。固定种子仍存在浮点规约差异。并行回放在落盒时出现腕力分量相差 11.47 N 的样本。某次撤手末步，盒 1 的持续支撑判据丢失。复测只能检验类似机理，不能补回原始载荷。视频时序正例相对 CPU 的位置 RMS 为 0.0728 mm，跌落轨迹峰差为 18.36 mm，出现在 140.20 s 的 box7。微米级冻结姿态通过不能外推到任意夹持。同一局部区域的 196,608 次 GPU 几何扰动中，原两轴初筛漏掉 13 处深度矛盾。完整分离轴复核后，严格组拒绝 50 次，sat 拒绝 0 次。不能据此估计真机故障率。 |
| 动力学 | 3.17 归档中，从每个自由子树的动量变化扣除重力和接触冲量。四条主轨每控制窗单轴等效力残差小于 0.001 N，关键窗单轴力矩残差不超过 0.00311 N·m。主片末段桌面反力 50.695 N，与托盘和六盒总重相符。搭桥时下侧压量超 11 mm 软限位 0.287 mm，仍在 0.5 mm 允许余量内，须对该处单独实测。4.1 GPU 的 21 棵自由树按 40 ms 核对线动量，五轨最大轴向等效力残差 0.01793 N。 |

### 6.3 防作弊

| 潜在捷径 | 独立复核 |
| --- | --- |
| 按帧驱动纸托或把盒焊到手上 | 核查 14 个驱动目标只属于腕爪，11 个托和 10 个盒根部自由，禁外力、运动捕捉体与载荷重力补偿。只给腕指令重算全态哈希。 |
| 用盒撑盘或夹着盒等到终帧 | 先要求空盘自持。逐子步核对承载交接，末窗禁手接触并另延长 30 s。 |
| 靠穿透、撕开接缝或过量侧压挤入 | 接触深度上限 1.6 mm，角缝 3 mm，板内连接 2.5 mm，上下侧压不超过 17/11.5 mm。保留首次越界，拒绝 23 组动作对照中的 9 组。 |
| 根据脚本名标失败，或用阶段快照充当整段成功 | 按提离、接触、倾角和越沿事件重判。tip 和 bridge 的末步是示范截断，Gym 仍可恢复。完整评估须从 reset 开始。 |
| 向策略泄露状态或把越界样本丢出分母 | 只输入传感器观测，禁用 info、种子、折角真值和示范标签。用相同留出起点比较三种策略并计入越界。 |
| 跳过碰撞、容忍失夹缺帧或只报告快的片段 | 完整测速绑定同初态、同一动作哈希与 80 个子步。保留所有拒绝项，每步检查握持与支撑重叠。局部吞吐单列。 |

### 6.4 标定依据与专家复核

专家应先核对实物刀模、胶线、装载与折痕往复曲线，再复核同一组参数能否解释滑移、回弹与插入力。暂无正式签核。现有方法依据为候选夹爪几何和匿名图像统计。蓝带消退按每段前五个样本中位数定基线并要求持续过阈值。遮挡、投影和腕姿都可能改变读数。实物样本数仅计可核验台架测量。

### 6.5 成功和失败机理

**成功**　3.17 归档中，success 和时序拟合 paced 各用 3,977 步完成六次载荷交接，159.08 s 达标。两条共用前 990 步。额外保持 30 s 的最大盒心漂移分别为 0.520 和 0.681 mm。取消整理只剩 4 盒达标，单独取消最后挤压仍成功。

**失败**　3.17 归档中，tip 在 50.12 s 右手失触，50.36 s 越过 62°，随后由左爪非垫部位支撑。bridge 在 98.64 s 记录右手失触，盒未提离，脱手后桌面和盘沿共同承重 2.2 s，末段分别为 4.224 和 4.016 N。drop 在 139.80 s 失触，连续 9 个无接触窗共 0.36 s，140.16 s 越桌终止，未观测着地。4.1 CPU 与修正 GPU 的倾倒、搭桥及滑脱事件分别在 50.32、98.92、139.84 s，越桌在 140.20 s。

**反事实**　3.17 归档中，只改腕动作并保持同一物理配置。取消斜推的水平分量，倾角峰值降至 40.56°。浅夹后改直提，峰值仅 1.70°。取消前冲俯转且保持 71 mm 夹距指令，观察窗末仍有接触。对照只检验相关事件能否消失，未要求整段恢复成功。4.1 GPU 重做四项动作干预，三种指定失效均消失，取消整理使合格数由 6 降至 4。

### 6.6 强化学习有效性

**状态**　已评估双腕撑开子任务。全任务提供可训练 Gymnasium 接口、示范与 23 个阶段起点。六盒成功来自参考控制器，未训练端到端装箱策略。

**观测**　全任务用 54 维本体观测，含腕爪位置、速度、控制目标和两腕六维力矩传感器，可加头部和双腕 RGB。835 维真值仅供诊断。开盘子任务用 34 维阶段、上次深度、双腕图像特征和力矩。4.1 GPU 的策略输入是 54 维本体量。GPU Gym 支持独立只读 RGB 渲染，标定的三路图像观测从 CPU 入口获取。

**动作**　全任务 14 维归一化增量，左右腕依次为 dx、dy、dz、偏航、俯仰、夹距、滚转。开盘在脚本接近后做两次四选一，依次选择插指深度与跟随弧长。

**奖励与硬约束**　全任务按抽盘、开盘、抓取、装入和保持的势函数差计分，扣动作成本，成功加 12，失败终止扣 5，越界撤销已有正进度。也可用稀疏成功奖励。开盘按成功、越界或普通失败计终值，再扣峰值垫力成本。GPU 采用势函数差。设备接口在终止的同一步重置，超时估值读取重置前的观测。

**评估**　3.17 归档中，训练种子 1200–1263，各覆盖 16 对动作，共 1,024 条。留出 7200–7263，在相同 64 个起点上，拟合 Q 迭代、固定最佳动作和随机动作分别成功 60、40、6 次，越界 4、20、25 次。测试全任务时需另外留出未见布局、材质和整段真机任务。4.1 CPU 沿用冻结策略与原留出集，三组分别成功 59、40、6 次，越界 5、20、25 次。GPU 有 11 次完整训练测试，共执行 275 次策略更新、140,800 个转移。逐次重算动作、优势与权重。另 5 次因异常中断并单列，重跑不覆盖原记录。仅验证训练流程。

## 引擎适配与已做改动

| 引擎与组件 | 证据级别与范围 | 结果 | 本地处理和限制 | 证据 |
| --- | --- | --- | --- | --- |
| **MuJoCo** 3.17.0<br>Newton · elliptic · implicitfast · Gymnasium 1.4.0 | 整项归档<br>自由折托、闭链夹爪与商品盒，固定步长的完整双腕任务和开盘训练。 | 两条相关成功参考，三种接触失效。策略测试仅覆盖撑开。步长和材料变化均可改变结果。 | 使用发行版，未改内核。新增斜折翼与壁面离散、限速控制、接触审计和 Gym 接口。 | [载荷与失效事件](../../evidence/stone/mechanisms.json) · [同源时序拟合](../../evidence/stone/paced-summary.json) · [七档步长](../../evidence/stone/steps.csv) · [折面离散和对照](../../evidence/stone/tests.json) · [开盘策略评估](../../runners/stone/stone/reports/gusset/opening/metrics.json) |
| **MuJoCo** 3.17.0<br>hold2 · global substepping | 诊断<br>外部速度触发的整场子步调度。15 个诊断组合包括不同阻抗比和较缓的搭桥动作。 | 搭桥在 impratio 18 和 22 的固定步长试验超出板内接缝上限，启用调度后两项保留事件且通过。标称搭桥细化 15/2532 个控制窗。 | Python 调度器同步改变全局步长、驱动插值和审计时长，未改接触内核。不能据此保证任意策略稳定。 | [速度触发的全局子步](../../evidence/stone/adaptive.csv) |
| **MuJoCo** 4.1.0<br>CPU · implicitfast · elliptic · Gymnasium 1.4.0 | 整项归档<br>4.1 双精度参考。两条正例、三条负例及冻结开盘策略。 | 15,302 步观测与奖励逐步通过。原 XML 独立积分的位置与速度最大偏差均为零。跌落轨多保持 40 ms。 | 发行版内核。按版本读取 23 个新断点和传感器。 | [4.1 参考生成与校验](../../runners/stone/stone/v41.py) · [完整 MJCF](../../runners/stone/stone/scenes/gusset/full.xml) · [4.1 独立核验](../../runners/stone/stone/reports/gusset41/verified.json) · [4.1 冻结策略留出集](../../runners/stone/stone/reports/gusset41/opening/metrics.json) |
| **Newton** 1.9.0<br>MuJoCo Warp 4.1.0 · Warp 1.20.1 · baseline | 诊断<br>固定 0.5 ms 原生接触。对视频时序动作做单世界计时对照。 | search8 两次均完成六盒。整段 RTF 中位数 0.454。首次共卡且任务未通过的记录单独保留。 | Newton 为布局与控制提供映射，物理参数使用原始编译模型。逐子步调用 SolverMuJoCo。 | [Newton 与 MJWarp 接入](../../runners/stone/stone/gpu/bridge.py) · [GPU 实测与拒绝记录](../../runners/stone/stone/reports/gusset41/gpu/summary.json) · [GPU 分步读数](../../runners/stone/stone/reports/gusset41/gpu/samples.npz) |
| **Newton** 1.9.0<br>MuJoCo Warp 4.1.0 · Warp 1.20.1 · symbolic · Schur | 诊断<br>保留原生碰撞，固定初态和视频时序动作，含主机计分和记录。 | search8 两次通过，整段 RTF 中位数 0.815，配对提速 1.79×。首盒 20 次短窗中合格 19 次。 | 重排碰撞流与约束调度，依据当前雅可比做稀疏分块消元，保留数值填充。 | [GPU 实测与拒绝记录](../../runners/stone/stone/reports/gusset41/gpu/summary.json) · [GPU 分步读数](../../runners/stone/stone/reports/gusset41/gpu/samples.npz) · [稀疏牛顿方向](../../runners/stone/stone/gpu/symbolic.py) · [离线交叉核验](../../runners/stone/stone/gpu/evidence.py) |
| **Newton** 1.9.0<br>MuJoCo Warp 4.1.0 · Warp 1.20.1 · sat_bidir · CUDA Graphs | 整项归档<br>主机与设备分别复核五条完整示范。两条成功，三条复现指定失效。 | 双计分与动量组覆盖 1,224,160 子步，无溢出或零法向。另按五条示范核对设备与主机计分，最大奖励差 2.04e-07。设备计分整段 RTF 中位数 0.982。另做同记录量反序对照，耗时中位数由 355.76 s 降至 162.28 s，提速 2.19×。另在接触算法固定时，四次整程对照均通过，优化约束求解后吞吐从 15.27 提高至 24.58 步/秒（1.609×）。另用 25 Hz 固定时钟实测两轮，计入积压后按期率为 56.32% / 57.41%，最大迟到 37370.20 ms。均未计策略推理。 | 在 symbolic 上修复首见证点重合、EPA 漏检和零法向。小凸网格发生反向接触时，使用独立分离轴检查深度与方向，重搜见证点。对网格间异常深穿透做双精度复核。交接与穿透判据不变。 | [GPU 实测与拒绝记录](../../runners/stone/stone/reports/gusset41/gpu/summary.json) · [GPU 分步读数](../../runners/stone/stone/reports/gusset41/gpu/samples.npz) · [Newton 与 MJWarp 接入](../../runners/stone/stone/gpu/bridge.py) · [稀疏牛顿方向](../../runners/stone/stone/gpu/symbolic.py) · [退化接触样本](../../runners/stone/stone/reports/gusset41/ccd/cases.json) · [网格接触深度复核](../../runners/stone/stone/gpu/mesh_depth.py) · [插盒穿透样本](../../runners/stone/stone/reports/gusset41/ccd/depth/cases.json) · [网格接触回放](../../runners/stone/stone/gpu/verify_depth.py) · [插盒原始坐标](../../runners/stone/stone/reports/gusset41/ccd/depth/cases.npz) · [退化接触修正](../../runners/stone/stone/gpu/manifold.py) · [交接失夹复算](../../runners/stone/stone/gpu/grip_checks.py) · [纯设备训练接口](../../runners/stone/stone/gpu/tensor.py) · [离线交叉核验](../../runners/stone/stone/gpu/evidence.py) · [25 Hz 周期测量](../../runners/stone/stone/gpu/cadence.py) · [网格接触扰动](../../runners/stone/stone/gpu/verify_sweep.py) · [同姿态接触复算](../../runners/stone/stone/gpu/verify_faults.py) · [4.1 双端同步回放](../../evidence/stone/cpu-cuda.mp4) · [逐帧时钟与最大位置差](../../evidence/stone/cpu-cuda.csv) |
| **Newton** 1.9.0<br>MuJoCo Warp 4.1.0 · Warp 1.20.1 · sat_bidir_grouped · CUDA Graphs | 诊断<br>64 个并行世界交替使用两套成功参考。三种调度正反序各一次。另测局部交接、混合课程重置与策略更新。 | 同初态重复，sat_bidir、sat_bidir64、sat_bidir_grouped 分别完成 128/128、127/128、128/128。每秒转移数中位数为 232.1、302.0 和 523.7。sat_bidir_grouped 对 sat_bidir 同组整段倍率 2.256×。对照组 sat_bidir64 第 34 号世界在 49.9215 s 失去首盒的双侧夹持记录。CPU 与分离轴复算均显示指垫压入 88.24 µm，GPU 该侧无接触行。这次漏检归为数值问题，相关测速对照不报告倍率。保留了较早各组的所有失败记录。早期 batch3 第四轮世界 22 的盒 1 末步失去持续支撑。第五轮有一次显卡共用采样。本组在撤手阶段核对 225,068 组前一步已合格的盒子与控制周期，持续支撑未达标 0 次。每个世界只截取首次支撑丢失。复查了 0 组失力样本与 6 组固定对照，每组有三个子步的姿态和接触。 | 沿用 sat_bidir 的接触和计分。按本步约束组织消元队列和稀疏初始化，跨世界按几何对分组。 | [64 世界整程对照](../../runners/stone/stone/gpu/batch_speed.py) · [按几何对调度](../../runners/stone/stone/gpu/cohorts.py) · [分块消元队列](../../runners/stone/stone/gpu/schedule.py) · [并行提速判据](../../runners/stone/stone/gpu/qualify.py) · [GPU 分步读数](../../runners/stone/stone/reports/gusset41/gpu/samples.npz) · [GPU 实测与拒绝记录](../../runners/stone/stone/reports/gusset41/gpu/summary.json) · [探索接触样本](../../runners/stone/stone/reports/gusset41/ccd/exploration/cases.json) · [CUDA 训练示例](../../runners/stone/stone/gpu/learn.py) · [被拒绝的训练更新](../../runners/stone/stone/gpu/verify_rejected.py) · [同姿态接触复算](../../runners/stone/stone/gpu/verify_faults.py) · [多世界历史与腕力](../../runners/stone/stone/reports/gusset41/gpu/batches.npz) · [早期并行历史](../../runners/stone/stone/reports/gusset41/gpu/history.npz) · [训练原始记录](../../runners/stone/stone/reports/gusset41/gpu/learners.npz) · [重置前观测](../../runners/stone/stone/reports/gusset41/gpu/pre_reset.npz) · [并行回放与撤手见证](../../runners/stone/stone/reports/gusset41/gpu/witnessed.npz) · [方程和接触抽查](../../runners/stone/stone/reports/gusset41/gpu/diagnostics.npz) · [支撑丢失复核](../../runners/stone/stone/gpu/support_checks.py) · [重置前接触记录](../../runners/stone/stone/reports/gusset41/gpu/probes.npz) · [重置与支撑复查](../../runners/stone/stone/gpu/incidents.py) · [网格接触深度复核](../../runners/stone/stone/gpu/mesh_depth.py) · [网格接触回放](../../runners/stone/stone/gpu/verify_depth.py) · [牛顿停止与方向检查](../../runners/stone/stone/gpu/systems.py) · [牛顿方程重建](../../runners/stone/stone/gpu/rebuild.py) |

各引擎的驱动、自由度、控制组和判据有差异。请在同一协议内比较。

## 轨迹、对照与策略评估

### 4.1 双精度与 CUDA 对照

五条指令在 CPU 与 GPU 各积分一次。两端使用相同的 25 Hz 动作，每个周期刷新 80 次碰撞。三种失效中有 3 种的事件、纸盒与时刻完全一致。位置差按托盘和十个商品盒刚体原点统计。最后一列为 GPU 自由树线动量残差最大分量换算的力。

| 轨迹 | 步数 | 事件 | 合格 CPU / GPU | RMS / mm | 最大 / mm | 残差 / mN |
| --- | --- | --- | --- | --- | --- | --- |
| `paced` | 3977 | [六盒稳定](../../runners/stone/stone/reports/gusset41/paced/manifest.json) | 6 / 6 | 0.073 | 1.288 | 16.389 |
| `success` | 3977 | [六盒稳定](../../runners/stone/stone/reports/gusset41/success/manifest.json) | 6 / 6 | 0.105 | 0.837 | 12.989 |
| `tip` | 1311 | [tip_over_rim · 50.32 s](../../runners/stone/stone/reports/gusset41/tip/manifest.json) | 0 / 0 | 0.037 | 0.751 | 13.345 |
| `bridge` | 2532 | [bridge_from_stock · 98.92 s](../../runners/stone/stone/reports/gusset41/bridge/manifest.json) | 3 / 3 | 0.097 | 2.390 | 17.929 |
| `drop` | 3505 | [lost_over_edge · 139.84 s](../../runners/stone/stone/reports/gusset41/drop/manifest.json) | 3 / 3 | 0.207 | 18.361 | 12.571 |

跌落轨迹多保持一次伺服目标，在 140.20 s 越桌终止。最大位置差为 18.36 mm，出现在 140.20 s 的 box7。同帧出现失效无法证明接触力和位姿完全一致。负例的核验通过指复现指定失效。倾倒和搭桥保留恢复机会。冻结开盘策略在 4.1 CPU 成功 59/64，固定与随机动作分别为 40/64、6/64。

[设备计分、吞吐与退化接触复核](../../runners/stone/GPU.zh.md)

[九段同步视频](../../evidence/stone/cpu-cuda.mp4) · [逐帧时间和误差](../../evidence/stone/cpu-cuda.csv)

左侧为 CPU，右侧为 CUDA。逐帧表将剪辑时间对应到原始动作步。画面标注托底与十只盒子中最大的中心位置差。

### 纸盒接触的深度复核

重放三次插盒异常的积分前姿态。原生 EPA 给出毫米级穿透，CPU MuJoCo 和独立双精度分离轴计算得到微米级压入。沿法线平移纸盒，检查分离、轻触和深度压入。最后一列统计超过 1.6 mm 的真穿透中，全部接触行保持不变的姿态数。

| 配置 | 姿态 | 原生最大 mm | 几何最大 µm | 修正后最大误差 µm | 超限原样保留 |
| --- | --- | --- | --- | --- | --- |
| `checked` | 45 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `checked64` | 45 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `grouped` | 45 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `precise` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `precise64` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `precise_grouped` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `sat` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `sat64` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `sat_grouped` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `sat_axis` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `sat_axis64` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `sat_axis_grouped` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `sat_bidir` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `sat_bidir64` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |
| `sat_bidir_grouped` | 117 | 6.8890 | 4.7333 | 0.02746 | 6/6 |

[冻结输入](../../runners/stone/stone/reports/gusset41/ccd/depth/cases.json) · [复算代码](../../runners/stone/stone/gpu/verify_depth.py) · [接触求解](../../runners/stone/stone/gpu/mesh_depth.py)

对三个姿态施加同一组平移和旋转扰动。对原生深度超过 128 µm 的结果逐一做完整分离轴检查，再与两轴初筛比对。严格组要求压入超过 1 µm。sat 允许更小的压入，要求独立投影和第二次 EPA 求解均确认重叠，深度和位移误差都不超过压入量的 10% 且不超过 1 µm。两台设备共享同一组几何输入。这些样本只检验局部数值表现。

| 设备 | 查询 | 深度矛盾 | 初筛遗漏 | 其中 ≤1 µm 的矛盾 | 严格组拒绝 | sat 拒绝 | 未修正深接触最大误差 µm |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `cpu` | 196,608 | 10205 | 0 | 42 | 42 | 0 | 0.0105 |
| `cuda:0` | 196,608 | 12858 | 13 | 50 | 50 | 0 | 0.0080 |

### 被拒绝的训练批次

错误在更新参数前拦截。早期日志没有保存姿态，后续同种子的重试只能验证同类问题。记录数表示重置前保存的完整控制窗。表内更新从 1 编号，步和世界从 0 编号。

| 试验 | 配置 | 种子 | 更新 | 步 / 世界 | 错误位 | 记录数 |
| --- | --- | --- | --- | --- | --- | --- |
| `learn1` | `convex64` | 204 | 2 | — | — | 0 |
| `learn5` | `grouped` | 204 | 19 | 292 / 6 | `0x802000` | 0 |
| `learn7` | `grouped` | 204 | 7 | 103 / 6 | `0x802000` | 1 |
| `learn10` | `sat_grouped` | 204 | 25 | 388 / 14 | `0x400000` | 1 |
| `learn14` | `sat_axis_grouped` | 206 | 22 | 349 / 11 | `0x802000` | 2 |

用重置前记录复现拒绝，在相同姿态重新搜索，并沿法线向两侧平移纸盒。子步从 0 开始编号。负值表示压入。拒绝会中止多点裁剪，因此单点记录和原生裁剪后的最深接触可能不同。法向点积以独立分离轴为基准，接近 −1 表示反向。复算只验证这一局部过程。

| 试验 / 子步 | 接触对 | 拒绝时 µm | 原生裁剪后 µm | CPU µm | 分离轴 µm | 重算配置 | 重算裁剪后 µm | 法向点积 · 拒绝时 → 重算 | 微移数 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `learn7 / 46` | `box5_base_plus × box6_base_minus` | -174.4173 | -0.3129 | -0.2532 | -0.2532 | `sat` | -0.3129 | — → 1.000000 | 38 |
| `learn7 / 46` | `box5_base_plus × box6_base_minus` | -174.4173 | -0.3129 | -0.2532 | -0.2532 | `sat_grouped` | -0.3129 | — → 1.000000 | 38 |
| `learn7 / 46` | `box5_base_plus × box6_base_minus` | -174.4173 | -0.3129 | -0.2532 | -0.2532 | `sat_axis` | -0.3129 | — → 1.000000 | 38 |
| `learn7 / 46` | `box5_base_plus × box6_base_minus` | -174.4173 | -0.3129 | -0.2532 | -0.2532 | `sat_axis_grouped` | -0.3129 | — → 1.000000 | 38 |
| `learn10 / 70` | `box0 × box5_base_minus` | -1.9368 | -3999.8111 | -1.9665 | -1.9665 | `sat_axis` | -1.9757 | -0.999987 → 1.000000 | 10 |
| `learn10 / 70` | `box0 × box5_base_minus` | -1.9368 | -3999.8111 | -1.9665 | -1.9665 | `sat_axis_grouped` | -1.9757 | -0.999987 → 1.000000 | 10 |
| `learn14 / 41` | `box2_plus × box7_base_minus` | -694.0815 | -768.1146 | -768.6712 | -768.6712 | `sat_bidir_grouped` | -768.1146 | — → 0.999336 | 10 |
| `learn14 / 43` | `box2_plus × box7_base_plus` | -859.1826 | -1029.2362 | -1028.7882 | -1028.7882 | `sat_bidir_grouped` | -1029.2362 | — → 0.999631 | 10 |
| `learn14 / 41` | `box2_plus × box7_base_minus` | -694.0815 | -768.1146 | -768.6712 | -768.6712 | `sat_bidir` | -768.1146 | — → 0.999336 | 10 |
| `learn14 / 43` | `box2_plus × box7_base_plus` | -859.1826 | -1029.2362 | -1028.7882 | -1028.7882 | `sat_bidir` | -1029.2362 | — → 0.999631 | 10 |
| `learn7 / 46` | `box5_base_plus × box6_base_minus` | -174.4173 | -0.3129 | -0.2532 | -0.2532 | `sat_bidir` | -0.3129 | — → 1.000000 | 38 |
| `learn7 / 46` | `box5_base_plus × box6_base_minus` | -174.4173 | -0.3129 | -0.2532 | -0.2532 | `sat_bidir_grouped` | -0.3129 | — → 1.000000 | 38 |
| `learn10 / 70` | `box0 × box5_base_minus` | -1.9368 | -3999.8111 | -1.9665 | -1.9665 | `sat_bidir` | -1.9757 | -0.999987 → 1.000000 | 10 |
| `learn10 / 70` | `box0 × box5_base_minus` | -1.9368 | -3999.8111 | -1.9665 | -1.9665 | `sat_bidir_grouped` | -1.9757 | -0.999987 → 1.000000 | 10 |

[同姿态复核](../../runners/stone/stone/gpu/verify_faults.py)

### 约束方程的独立复算

在八种实际任务初态运行一个控制周期，记录每次线搜索后的停止判据，并在末个积分子步及观测边界提取真实方向。CPU 双精度按原始约束行重新计算质量项、椭圆摩擦锥反力、广义约束力和 Hessian。重建不读取分块消元计划。跳过分解必须由步长、改善量或梯度独立支持。另报告完整线性系统的范数向后误差。

| 配置 | 迭代 | 省去分解 | 方向样本 | 约束行 | 滑动锥块 | 向后误差 |
| --- | --- | --- | --- | --- | --- | --- |
| `convex` | 2160 | 285 | 30 | 15177 | 211 | 1.35e-09 |
| `symbolic` | 2143 | 289 | 28 | 14173 | 207 | 5.5e-11 |
| `cohort64` | 2155 | 289 | 28 | 14173 | 206 | 2.22e-11 |
| `checked` | 2151 | 288 | 28 | 14170 | 206 | 3.15e-11 |
| `grouped` | 2160 | 290 | 28 | 14182 | 202 | 1.51e-10 |
| `sat` | 2161 | 286 | 30 | 15171 | 213 | 1.88e-09 |
| `sat_grouped` | 2149 | 287 | 28 | 14179 | 207 | 7.08e-11 |
| `sat_axis` | 2143 | 287 | 28 | 14176 | 205 | 5.07e-11 |
| `sat_axis_grouped` | 2150 | 286 | 30 | 15171 | 212 | 9.64e-10 |
| `sat_bidir` | 2316 | 301 | 32 | 16148 | 263 | 2.54e-10 |
| `sat_bidir_grouped` | 2163 | 284 | 30 | 15180 | 214 | 9.32e-10 |

该检查验证所采样的方程和实现。纸板材料、折痕与真机腕力尚无实测标定，不能由数值残差推出实物正确性。

### 保持接触处理的性能对照

单世界正反序对照只切换约束雅可比、Hessian 组装和线性求解。64 世界对照只切换线程与队列调度。每轮保留全部世界的结果，均记录 80 个子步的接触完整性、逐盒交接历史和腕力。两个实验组的记录量不同，分别比较。吞吐包括未成功的转移。

| 轮次 | 配置 | 任务通过 | 转移/s | 位置 RMS mm | 腕力 RMS N | 腕力峰差 N | 独占 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `isolate1/1` | `convex_stock` | 1/1 | 16.54 | 0.1101 | 0.0933 | 2.864 | 是 |
| `isolate1/2` | `convex` | 1/1 | 28.38 | 0.1086 | 0.0823 | 2.118 | 是 |
| `isolate1/3` | `convex` | 1/1 | 28.10 | 0.0497 | 0.0894 | 2.539 | 是 |
| `isolate1/4` | `convex_stock` | 1/1 | 16.54 | 0.0577 | 0.0750 | 2.038 | 是 |
| `isolate2/1` | `checked_stock` | 1/1 | 16.51 | 0.0439 | 0.0760 | 2.432 | 是 |
| `isolate2/2` | `checked` | 1/1 | 28.35 | 0.0733 | 0.0903 | 2.132 | 是 |
| `isolate2/3` | `checked` | 1/1 | 28.01 | 0.1175 | 0.1050 | 3.345 | 是 |
| `isolate2/4` | `checked_stock` | 1/1 | 16.49 | 0.0623 | 0.0683 | 2.064 | 是 |
| `isolate3/1` | `sat_bidir_stock` | 1/1 | 15.27 | 0.0666 | 0.1000 | 3.089 | 是 |
| `isolate3/2` | `sat_bidir` | 1/1 | 24.65 | 0.0681 | 0.0979 | 2.890 | 是 |
| `isolate3/3` | `sat_bidir` | 1/1 | 24.52 | 0.3329 | 0.2351 | 9.353 | 是 |
| `isolate3/4` | `sat_bidir_stock` | 1/1 | 15.28 | 0.0454 | 0.0736 | 2.040 | 是 |
| `batch5/1` | `sat_bidir` | 64/64 | 250.43 | 0.1509 | 0.1251 | 11.930 | 是 |
| `batch5/2` | `sat_bidir64` | 63/64 | 303.05 | 0.1187 | 0.1033 | 10.826 | 是 |
| `batch5/3` | `sat_bidir_grouped` | 64/64 | 520.57 | 0.1371 | 0.1139 | 11.065 | 是 |
| `batch5/4` | `sat_bidir_grouped` | 64/64 | 526.90 | 0.1274 | 0.1092 | 12.696 | 是 |
| `batch5/5` | `sat_bidir64` | 64/64 | 300.97 | 0.1154 | 0.0973 | 12.087 | 是 |
| `batch5/6` | `sat_bidir` | 64/64 | 213.85 | 0.1289 | 0.1052 | 11.168 | 是 |

| 组 | 对照 | 候选 | 合格倍率 | 拒绝项 |
| --- | --- | --- | --- | --- |
| `isolate1` | `convex_stock` | `convex` | 1.708× | 通过 |
| `isolate2` | `checked_stock` | `checked` | 1.708× | 通过 |
| `isolate3` | `sat_bidir_stock` | `sat_bidir` | 1.609× | 通过 |
| `batch5` | `sat_bidir` | `sat_bidir64` | — | task |
| `batch5` | `sat_bidir` | `sat_bidir_grouped` | 2.256× | 通过 |
| `batch5` | `sat_bidir64` | `sat_bidir_grouped` | — | task |

batch3 第四轮的一个世界在末步丢失持续支撑，尽管位置接近且此前已合格六盒。第五轮检测到其他进程使用显卡。这组不报告合格倍率。最大腕力差超过 10 N，位置 RMS 和成功数不足以验证力反馈保真度。128 世界插盒短窗也保留一次自动重置，新增逐子步诊断用于追踪同类问题。单世界吞吐接近平均实时，个别周期仍超过 40 ms。

### 25 Hz 控制按期率

固定每 40 ms 放行一个动作，完成设备计分和同步后取时。每轮均需执行全部动作，前面步骤积压的时间计入迟到。此处独立测量控制期限，排除策略推理和渲染。

| 轮次 | 任务通过 | 按期步数 | 按期率 | 执行 P95 ms | 连续超时峰值 | 最大迟到 ms |
| --- | --- | --- | --- | --- | --- | --- |
| `clock1/1` | 是 | 2278/3977 | 57.28% | 70.31 | 780 | 12096.17 |
| `clock1/2` | 是 | 2295/3977 | 57.71% | 69.89 | 780 | 11666.37 |
| `clock2/1` | 是 | 2240/3977 | 56.32% | 129.42 | 780 | 37370.20 |
| `clock2/2` | 是 | 2283/3977 | 57.41% | 129.67 | 780 | 36963.02 |

### 3.17 原始轨迹与影片

五条参考共享模型和初态。最后一列为独立 XML 重算的单轴等效力残差峰值。点击事件和残差查看原记录。

| 轨迹 | 步数 | 时长 / s | 合格盒数 | 事件 | Gym 末态 | 残差 / mN |
| --- | --- | --- | --- | --- | --- | --- |
| `success` | 3977 | 159.08 | 6 | [success](../../runners/stone/stone/reports/gusset/success/result.json) | success | [0.117](../../runners/stone/stone/reports/gusset/success/balance.json) |
| `paced` | 3977 | 159.08 | 6 | [success](../../runners/stone/stone/reports/gusset/paced/result.json) | success | [0.120](../../runners/stone/stone/reports/gusset/paced/balance.json) |
| `tip` | 1311 | 52.44 | 0 | [tip_over_rim](../../runners/stone/stone/reports/gusset/tip/result.json) | running · 截断 | [0.143](../../runners/stone/stone/reports/gusset/tip/balance.json) |
| `bridge` | 2532 | 101.28 | 3 | [bridge_from_stock](../../runners/stone/stone/reports/gusset/bridge/result.json) | running · 截断 | [0.452](../../runners/stone/stone/reports/gusset/bridge/balance.json) |
| `drop` | 3504 | 140.16 | 3 | [off_table](../../runners/stone/stone/reports/gusset/drop/result.json) | off_table | [0.117](../../runners/stone/stone/reports/gusset/drop/balance.json) |

### 斜折翼如何改变展开顺序

匹配短端约 40° 的时刻，旧四板模型的长边为 34.9°，带斜折翼的模型为 65.7°。两版腕动作不同，画面只比较响应。左右源时钟分别保存在 CSV 中。

![短端折角匹配的角部特写](../../evidence/stone/corner.jpg)

[MP4](../../evidence/stone/corner.mp4) · [关键帧](../../evidence/stone/corner.jpg) · [CSV](../../evidence/stone/corner-clock.csv)

### 只改腕动作的对照

左为原轨，右为对照。每帧推进一个 40 ms 控制窗，按 10 fps 慢放。掉落原轨在越桌后定格，右侧再运行 2 s。CSV 标出定格帧。

| 原轨 | 动作修改 | 仿真对照与读数 |
| --- | --- | --- |
| [tip](../../evidence/stone/tip-controls.json) | `without_xy` | [MP4](../../evidence/stone/tip.mp4) · [关键帧](../../evidence/stone/tip.jpg) · [CSV](../../evidence/stone/tip-clock.csv) |
| [bridge](../../evidence/stone/bridge-controls.json) | `vertical_pick` | [MP4](../../evidence/stone/bridge.mp4) · [关键帧](../../evidence/stone/bridge.jpg) · [CSV](../../evidence/stone/bridge-clock.csv) |
| [drop](../../evidence/stone/drop-controls.json) | `pitch_0pct` | [MP4](../../evidence/stone/drop.mp4) · [关键帧](../../evidence/stone/drop.jpg) · [CSV](../../evidence/stone/drop-clock.csv) |

### 3.17 双腕撑开子任务

| 策略 | 成功 | 越界 | 其他失败 | 平均回报 |
| --- | --- | --- | --- | --- |
| 拟合 Q 迭代 | 60/64 | 4 | 0 | 0.852 |
| 固定动作 | 40/64 | 20 | 4 | 0.380 |
| 随机动作 | 6/64 | 25 | 33 | -0.257 |

脚本接近后只学习深度和跟随弧长。开盘验收要求松手后空盘持续自立至少 0.5 s。六盒主片由参考控制器生成。

## 从初态复现

[安装、训练与复现指南](../../runners/stone/README.zh.md) · [五次复跑与四组动作干预](../../evidence/stone/reproduction.json)

4.1 使用 Python 3.12。下列命令从仓库根目录开始，先核验存档，再在 CUDA 上执行完整视频时序动作。

```shell
cd runners/stone
python -m pip install -r requirements-gpu.txt
python -m stone.gpu.evidence check
python -m stone.gpu.bench run --preset sat_bidir --modes paced --out ./gpu41
```

复算原 3.17 记录时使用独立的 Python 3.14 环境，从仓库根目录运行。每次复算指定新输出目录。只回放腕动作，不读入物体状态。

```shell
cd runners/stone
python -m pip install -r requirements-3.17.txt
python -m stone.paper_quickstart
python -m stone.paper_gym success paced tip bridge drop --workers 5
python -m stone.reproduce success --out ../../work/C10/success --balance
```

全片为仿真。角部对照按同一短端角度配对，两版腕轨迹不同。实拍仅有匿名汇总，图像几何不能单独确认接触力。

## 协议与证据索引

[stone-v1](../../evidence/stone/protocol.json) · [stone-41](../../evidence/stone/protocol-4.1.json)

| 证据 | 说明 |
| --- | --- |
| [独立复算](../../evidence/stone/reproduction.json) | 从初态复算五条轨迹和四组干预，记录完整轨迹哈希。 |
| [复现入口](../../runners/stone/stone/reproduce.py) | 从归一化腕命令积分，也可独立加载 XML 复核动量。 |
| [完整 MJCF](../../runners/stone/stone/scenes/gusset/full.xml) | 按相对路径引用夹爪网格。模型和动作摘要见协议。 |
| [候选夹爪来源](../../runners/stone/stone/assets/robotiq_2f85/provenance.json) | 保留 ROS-Industrial 许可和逐文件哈希。实机型号待确认。 |
| [动作与转移](../../runners/stone/stone/reports/gusset/dataset/manifest.json) | 四条主轨共 11,324 步，含示范截断标记。 |
| [拟合版动作](../../runners/stone/stone/reports/gusset/paced/manifest.json) | 另 3,977 步，复用 success 数组键。 |
| [阶段起点](../../runners/stone/stone/reports/gusset/starts/verified.json) | 23 个起点恢复验证，仅供课程训练。 |
| [载荷与失效事件](../../evidence/stone/mechanisms.json) | 主轨逐窗动力学、倾角、搭桥支撑及自由飞行。 |
| [交接与弯曲](../../evidence/stone/handoffs.json) | 六次提离和托底接管，30.92 s 的长边峰值弯曲。 |
| [同源时序拟合](../../evidence/stone/paced-summary.json) | 按同一示范拟合抓放时间，未作为独立留出。 |
| [七档步长](../../evidence/stone/steps.csv) | 四条主轨共 28 次，区分事件一致、状态一致及越界。 |
| [折面离散和对照](../../evidence/stone/tests.json) | 38 项局部试验，从折托起点运行。 |
| [23 组动作干预](../../evidence/stone/interventions.csv) | 列出更改的轴、时间窗、越界项与结果。 |
| [96 次扰动](../../evidence/stone/perturbations.csv) | 按相同种子配对，越界保留在分母。 |
| [分组统计](../../evidence/stone/validation.json) | 含失败对照和拨缝时的上缘净空估计。 |
| [速度触发的全局子步](../../evidence/stone/adaptive.csv) | 固定步长与 hold2 的诊断，light 指较缓搭桥动作。 |
| [开盘能量](../../evidence/stone/energy_0.5ms.json) | 前 990 步分段功与能量残差。 |
| [静力可行性](../../evidence/stone/statics.json) | 冻结几何上求可行接触力，仅检验支撑可能性。 |
| [展开节奏](../../evidence/stone/tempo.csv) | 改变撑开时长，记录蓝带和越界。 |
| [匿名图像约束](../../evidence/stone/image-priors.json) | 单段参考、另 97 段和 12 个末态的图像诊断。无原片、绝对测力或专家签核。 |
| [仿真视频和时钟](../../evidence/stone/media.json) | 五部仿真片的哈希、关键帧和时钟。旧版仅留对照与源摘要。 |
| [开盘训练](../../runners/stone/stone/train_opening.py) | 离线有限时域拟合 Q 迭代及配对评估。 |
| [开盘策略评估](../../runners/stone/stone/reports/gusset/opening/metrics.json) | 64 个配对留出起点，含固定和随机基线。 |
| [开盘策略敏感性](../../evidence/stone/transfer.json) | 冻结策略后细化步长并扩大材料扰动。 |
| [4.1 独立核验](../../runners/stone/stone/reports/gusset41/verified.json) | 23 个课程断点与回放核验。逐轨数据见 4.1 协议。 |
| [4.1 双端同步回放](../../evidence/stone/cpu-cuda.mp4) | 左侧为 CPU，右侧为 CUDA。九段片段包含斜折翼撑开和三种失效。 |
| [逐帧时钟与最大位置差](../../evidence/stone/cpu-cuda.csv) | 按帧列出对应控制步以及差异最大的托底或纸盒。 |
| [4.1 冻结策略留出集](../../runners/stone/stone/reports/gusset41/opening/metrics.json) | 沿用原策略与 64 个留出种子，仅评估开盘。 |
| [GPU 实测与拒绝记录](../../runners/stone/stone/reports/gusset41/gpu/summary.json) | 整程筛选、机理、交接与并行吞吐分别记录。 |
| [GPU 分步读数](../../runners/stone/stone/reports/gusset41/gpu/samples.npz) | 包含时长、独占采样、位姿差、判定标记和奖励。 |
| [多世界历史与腕力](../../runners/stone/stone/reports/gusset41/gpu/batches.npz) | 逐盒交接、整盘计时与两套指令的峰差窗口。 |
| [早期并行历史](../../runners/stone/stone/reports/gusset41/gpu/history.npz) | 含 batch1 和 batch2 的读数及失夹诊断。 |
| [并行回放与撤手见证](../../runners/stone/stone/reports/gusset41/gpu/witnessed.npz) | 逐盒记录及首个支撑丢失时的积分前姿态、接触点与对照。 |
| [重置前观测](../../runners/stone/stone/reports/gusset41/gpu/pre_reset.npz) | 逐步保留自重置前观测，以便重算回报。 |
| [方程和接触抽查](../../runners/stone/stone/reports/gusset41/gpu/diagnostics.npz) | 保存重建牛顿方向、凸网格扰动和盒底碰撞试验所需的原始记录。 |
| [支撑丢失复核](../../runners/stone/stone/gpu/support_checks.py) | 冻结积分前姿态，核对设备接触、双精度间距与独立分离轴投影。 |
| [训练原始记录](../../runners/stone/stone/reports/gusset41/gpu/learners.npz) | 保留各轮观测、动作、优势及权重，用于独立复算。 |
| [撤手载荷 batch4/1 · checked](../../runners/stone/stone/reports/gusset41/gpu/support17.npz) | 逐子步保留撤手阶段全部托底力。 |
| [撤手载荷 batch4/2 · checked64](../../runners/stone/stone/reports/gusset41/gpu/support18.npz) | 逐子步保留撤手阶段全部托底力。 |
| [撤手载荷 batch4/3 · grouped](../../runners/stone/stone/reports/gusset41/gpu/support19.npz) | 逐子步保留撤手阶段全部托底力。 |
| [撤手载荷 batch4/4 · grouped](../../runners/stone/stone/reports/gusset41/gpu/support20.npz) | 逐子步保留撤手阶段全部托底力。 |
| [撤手载荷 batch4/5 · checked64](../../runners/stone/stone/reports/gusset41/gpu/support21.npz) | 逐子步保留撤手阶段全部托底力。 |
| [撤手载荷 batch4/6 · checked](../../runners/stone/stone/reports/gusset41/gpu/support22.npz) | 逐子步保留撤手阶段全部托底力。 |
| [撤手载荷 batch5/1 · sat_bidir](../../runners/stone/stone/reports/gusset41/gpu/support23.npz) | 逐子步保留撤手阶段全部托底力。 |
| [撤手载荷 batch5/2 · sat_bidir64](../../runners/stone/stone/reports/gusset41/gpu/support24.npz) | 逐子步保留撤手阶段全部托底力。 |
| [撤手载荷 batch5/3 · sat_bidir_grouped](../../runners/stone/stone/reports/gusset41/gpu/support25.npz) | 逐子步保留撤手阶段全部托底力。 |
| [撤手载荷 batch5/4 · sat_bidir_grouped](../../runners/stone/stone/reports/gusset41/gpu/support26.npz) | 逐子步保留撤手阶段全部托底力。 |
| [撤手载荷 batch5/5 · sat_bidir64](../../runners/stone/stone/reports/gusset41/gpu/support27.npz) | 逐子步保留撤手阶段全部托底力。 |
| [撤手载荷 batch5/6 · sat_bidir](../../runners/stone/stone/reports/gusset41/gpu/support28.npz) | 逐子步保留撤手阶段全部托底力。 |
| [网格接触深度复核](../../runners/stone/stone/gpu/mesh_depth.py) | 用独立轴投影检查接触深度，矛盾无法解决时拒绝转移。 |
| [插盒穿透样本](../../runners/stone/stone/reports/gusset41/ccd/depth/cases.json) | 由三次异常保存的积分前姿态，包含原始世界号和子步索引。 |
| [插盒原始坐标](../../runners/stone/stone/reports/gusset41/ccd/depth/cases.npz) | 用原始积分前坐标复现碰撞。 |
| [网格接触回放](../../runners/stone/stone/gpu/verify_depth.py) | 独立复核目标接触，检查深穿透对照是否原样保留。 |
| [重置前接触记录](../../runners/stone/stone/reports/gusset41/gpu/probes.npz) | 独立插盒和撤手窗口。保存对照和异常周期全部子步。 |
| [牛顿停止与方向检查](../../runners/stone/stone/gpu/systems.py) | 依据停止前的状态核查跳过分解是否合理，用双精度重解方向。 |
| [牛顿方程重建](../../runners/stone/stone/gpu/rebuild.py) | 依据约束行和摩擦状态独立复算惯性、反力与 Hessian。 |
| [重置与支撑复查](../../runners/stone/stone/gpu/incidents.py) | 重建动作目标和事件集合，按子步核对全部 65 组载荷。 |
| [退化接触样本](../../runners/stone/stone/reports/gusset41/ccd/cases.json) | 主集 13 个姿态。另有 2 个相邻盒切触和 2 个大凸包样本。 |
| [4.1 参考生成与校验](../../runners/stone/stone/v41.py) | 从动作积分并复核 XML、奖励与末态。 |
| [Newton 与 MJWarp 接入](../../runners/stone/stone/gpu/bridge.py) | 保留原始 MJCF、校验映射及系数。 |
| [稀疏牛顿方向](../../runners/stone/stone/gpu/symbolic.py) | 按当前约束行构造消元顺序。 |
| [纯设备训练接口](../../runners/stone/stone/gpu/tensor.py) | 设备奖励、终止与同一步局部重置。 |
| [离线交叉核验](../../runners/stone/stone/gpu/evidence.py) | 复算同动作配对、计时、接触和计分证据。 |
| [退化接触修正](../../runners/stone/stone/gpu/manifold.py) | 重排重合首点，仅在几何条件满足时重试。 |
| [25 Hz 周期测量](../../runners/stone/stone/gpu/cadence.py) | 以起始时钟为准逐步计算迟到时间。 |
| [网格接触扰动](../../runners/stone/stone/gpu/verify_sweep.py) | 逐一核算异常与未修正的深接触。 |
| [同姿态接触复算](../../runners/stone/stone/gpu/verify_faults.py) | 从重置前记录恢复拒绝姿态，检查深度、法向和两侧微移。 |
| [被拒绝的训练更新](../../runners/stone/stone/gpu/verify_rejected.py) | 错误日志与带完整姿态的样本分开核对。 |
| [交接失夹复算](../../runners/stone/stone/gpu/grip_checks.py) | 从实际接触力重建指垫合力，按冻结姿态另算双精度间隙、方向和作用点。 |
| [探索接触样本](../../runners/stone/stone/reports/gusset41/ccd/exploration/cases.json) | 两个触发接触错误位的探索姿态来自种子 204 与 205。 |
| [CUDA 训练示例](../../runners/stone/stone/gpu/learn.py) | 在设备上估计优势和更新策略，逐次独立核算。 |
| [64 世界整程对照](../../runners/stone/stone/gpu/batch_speed.py) | 逐世界记录终止、判定和错误，保留未通过的世界。 |
| [分块消元队列](../../runners/stone/stone/gpu/schedule.py) | 每次前向计算依当前约束图产生队列与上三角读集。 |
| [按几何对调度](../../runners/stone/stone/gpu/cohorts.py) | 粗筛中让同一几何对的不同世界相邻。 |
| [并行提速判据](../../runners/stone/stone/gpu/qualify.py) | 相同负载、独占、正反顺序完整、全部任务通过且零法向异常数为零。 |

实测或专家核准须另存证据。方法资料只用于设计试验。
