# 公考题库 · GitHub 生态调研报告

> 调研时间：2026-12-13
> 目的：在正式抓取「2025–2027 国考/省考/事业编 行测真题」前，先摸清开源生态里已经有什么、别人怎么抓的、有哪些坑。
> 结论：**公考行测真题已经被抓完并开源了**（515 套 / 58,890 题，图片全本地化）。我们真正要补的是 **2027 增量 + 事业编 + 个别缺省**。

---

## 一、结论先行

| 判断 | 依据 |
|---|---|
| 公考行测真题全量已被开源 | `ERRRC/xingcezhenti` + `Yym11345/xingce-tiku-deploy`：515 套卷 / 58,890 题 / 39,454 张图 / 2,049 份材料，2016–2026 全覆盖 |
| 我们要抓的 2025/2026 部分，开源数据已覆盖 | 515 套含 2025、2026 全部国考+省考卷 |
| 真正的缺口 = 2027 + 事业编 | 开源数据止于 2026；事业编（职测/综应）无人系统整理 |
| 抓取技术路线有两条，各有成熟实现 | DOM 提取（Chrome 扩展）vs API 直连（Python/Node） |
| 我已验证 API 直连在本机可用 | `papers/v2` / `papers/{id}/sheet` / `solutions?ids=` 三接口全部 200，纯只读 |

---

## 二、抓取工具（别人怎么抓的）

### 2.1 API 直连路线（推荐，我已实测打通）

| 项目 | 星 | 语言 | 做法 |
|---|---:|---|---|
| [mkih76/slb](https://github.com/mkih76/slb) | - | Python | 完整爬虫：分类→试卷列表→创建练习→**直接下整卷 PDF**（`urlimg.fenbi.com/api/pdf/tiku/{type}/exercise/{id}`） |
| [YSMull/fenbi-helper](https://github.com/YSMull/fenbi-helper) | - | Node | 粉笔助手，暴露了最全的接口清单（见下） |
| [crush119/gongkao-ai](https://github.com/crush119/gongkao-ai) | - | Node | 拦截粉笔报告接口，跨接口按 qid 合并「题目+作答+对错+用时」 |

**fenbi-helper 暴露的接口清单（已核对，可直接用）：**

```
GET  /api/xingce/categories?filter=keypoint        考点树
GET  /api/xingce/subLabels?examcatid=X             题型标签树
GET  /api/xingce/papers/v2?labelId=&examcatid=&toPage=   试卷列表
GET  /api/xingce/papers/{paperId}                  卷元数据
GET  /api/xingce/papers/{paperId}/sheet            ★ 卷内 questionIds + 模块划分
GET  /api/xingce/solutions?ids=1,2,3               ★ 题目全文（题干/选项/答案/解析/考点/来源）
GET  /api/xingce/question/meta?ids=                正确率/易错项
GET  /api/xingce/exercises/{exerciseId}            练习详情（含 userAnswers）
GET  /api/xingce/exercises/{exerciseId}/report/v2  成绩报告
POST /api/xingce/exercises                         创建练习（会污染历史，能不用就不用）
```

### 2.2 DOM 提取路线

| 项目 | 星 | 做法 |
|---|---:|---|
| [Moon-k-ctrl/mokao-chrome-extension](https://github.com/Moon-k-ctrl/mokao-chrome-extension) | 5 | 粉笔模考采集 Chrome 扩展（MV3）。content.js 里 `SELECTORS` 常量集中管理全部选择器；图片可选 Base64 内嵌；材料按题号区间挂接；直存 Obsidian |
| [deckcode/bq_spider](https://github.com/deckcode/bq_spider) | - | Selenium：自动登录→导航→自动做题→提答案→写 Excel |
| [cssfhzx/fenbi-review-skill](https://github.com/cssfhzx/fenbi-review-skill) | 2 | 粉笔 App 练习 PDF 自动复盘（解析文本层→判对错→错因→docx） |

**Moon-k 扩展踩过的坑（直接抄）：**
- 图片下载被 CORS 拦 → manifest 要加 `fb.fenbike.cn` / `fb.fbstatic.cn` 权限
- 资料分析材料有「独立容器」和「题目内嵌」两种结构，要双结构兼容
- 虚拟滚动会回收 DOM → 必须在同一次快照里把题目+材料一起提取
- 材料起始题号要双向推断（容器后第一题 / 容器前最后一题+1），四川卷这类无题号区间的要兜底

---

## 三、题库数据集（现成的）

| 仓库 | 星 | 规模 | 覆盖 | 格式 |
|---|---:|---|---|---|
| [ERRRC/xingcezhenti](https://github.com/ERRRC/xingcezhenti) | **3.5k** | 当前 72 套/8,418 题；宣称 515 套/58,890 题 | 2016–2026 国考+省考 | 按 6 模块分目录的 Markdown + `90-图片/` |
| [Yym11345/xingce-tiku-deploy](https://github.com/Yym11345/xingce-tiku-deploy) | 2 | **515 套 / 58,890 题（去重 27,449）/ 39,454 图 / 2,049 材料** | 同上，结构化 | 静态站 + `data/qs/*.json` 分片 |
| [36hxqw/gongkao-zhenti-knowledge](https://github.com/36hxqw/gongkao-zhenti-knowledge) | 5 | 11,393 行测 + 419 申论 + 3,536 图 | 国考 2000–2026、广东 2003–2026、湖北 2008–2026 | 知识库 markdown |
| [wookat/daan](https://github.com/wookat/daan) | 12 | **16.5 万题 / 609 套真题 / 49 套申论** | 公考全端 | 题库 App |
| [jangviktor-web/GongkaoNaoku](https://github.com/jangviktor-web/GongkaoNaoku) | - | 27,506 题 | 2016–2026 | 记忆排程（SM-2） |
| [Timothy-yqw19/qiuzhao-epi-bank](https://github.com/Timothy-yqw19/qiuzhao-epi-bank) | 7 | 697 题 | 秋招/银行 EPI | 题库 |

**ERRRC 数据的字段设计（值得对齐）：**
- 每套卷每个模块一篇笔记，标题是卷名，正文按题目顺序
- 每题标 `qid`（原始题库 id），可回溯
- 答案取官方题库；多选/判断以文字给出
- `90-图片/题目图`（题面图形）+ `90-图片/公式图`（解析里的公式渲染图）分开存
- 由 `workbench/scripts/export-raw-questions.mjs` 生成，可重复执行

**Yym11345 的工程经验：**
- 重复题占 **53.4%**（同题跨省重复），专项练习默认去重
- 图片：题目图 6,145 张转 WebP（222MB→85MB），公式图 33,309 张保持 PNG
- 静态站**不要**加 SPA rewrite（hash 路由），否则缺失图片会返回 HTML

---

## 四、刷题软件（开源）

| 项目 | 星 | 形态 | 特点 |
|---|---:|---|---|
| [ERRRC/kaogong-shuati](https://github.com/ERRRC/kaogong-shuati) | **337** | PWA + Capacitor（Android） | 行测/申论题库、错题本、AI 解析、离线优先、SQLite、自托管 |
| [xinghe-labs/kuangshuati](https://github.com/xinghe-labs/kuangshuati) | 18 | Flutter | 把真题装进手机，断网可刷 |
| [andesiwangzhiyi-alt/gongkao-shangantong](https://github.com/andesiwangzhiyi-alt/gongkao-shangantong) | 15 | 纯前端 | 上岸通：90+ 原创题、每日一练、模拟考、艾宾浩斯错题本 |
| [Yym11345/xingce-tiku-deploy](https://github.com/Yym11345/xingce-tiku-deploy) | 2 | 纯静态 | 套卷模考/专项/错题本/考点地图/统计，可 Docker 带账号 |
| [cskldjfhlfw/XingCe-GongZhuan-Chinese-Memory](https://github.com/cskldjfhlfw/XingCe-GongZhuan-Chinese-Memory) | 3 | 桌面小工具 | 记忆曲线、番茄钟、错题 docx AI 识别、N-Back |
| [Pithiest/Statistics-...](https://github.com/Pithiest/Statistics-and-Analysis-in-the-Administrative-Aptitude-Test) | 0 | HTML | 上传做题记录自动统计 |

---

## 五、考公 AI

### 5.1 开源 Skill / 工具

| 项目 | 星 | 能力 |
|---|---:|---|
| [liuyuexi1987/xingce-review-pro](https://github.com/liuyuexi1987/xingce-review-pro) | 78 | 行测复盘一体版｜行测 AI Skill：讲题、错题复盘、方法训练、题库管理 |
| [KeWang0622/kaogong-skill](https://github.com/KeWang0622/kaogong-skill) | - | 公务员+事业单位 AI 备考技能：行测、申论、**职测、综应、公基**、公文、面试与错题复盘 |
| [Why-com-ui/gongkao-practice.skill](https://github.com/Why-com-ui/gongkao-practice.skill) | - | 智能练习生成：公基、职测按考试类型/地区/省份/题量组卷 |
| [cssfhzx/fenbi-review-skill](https://github.com/cssfhzx/fenbi-review-skill) | 2 | 粉笔 PDF → 判对错 → 错因 → 复盘 docx |
| [swaylq/master-skill](https://github.com/swaylq/master-skill) | - | 考公培训行业分析 + 备考 SOP |

### 5.2 商业产品（2025–2026）

| 厂商 | AI 产品 | 状态 |
|---|---|---|
| 粉笔 | **「粉笔头」AI 教师大模型**、AI 面试点评、**AI 刷题系统班（399 元，约 5 万人次，收款约 2000 万）** | 2024 上线，2025-04 推出行业首个 AI 大班课 |
| 华图 | AI 面试点评（2025-05 上线），申论/行测 AI 产品规划中 | 路线与粉笔相似，偏教学 |
| 中公 | 「中公 AI 就业」子品牌 | 偏就业服务 |
| 第三方 | 半月谈、星光公考、B 站名师（花生十三/刘文超） | 内容型 |

行业共识：**题库是核心资产，模考大赛是最重要的获客手段**（粉笔模考累计 878 万人次参与）。

---

## 六、对我们任务的影响

### 6.1 原任务拆解

| 子任务 | 开源是否已有 | 建议 |
|---|---|---|
| 2025/2026 国考+省考行测 | ✅ 已全量开源（515 套） | **直接复用**，不必重抓；如要自主可控再增量校验 |
| 2027 国考（副省/地市/执法）+ 2027 省考（浙 A/B/C、粤、川、津） | ❌ 无 | **重点抓**：粉笔已有 9 套 |
| 事业编（职测/综应/公基）三年 | ❌ 无系统整理 | **重点抓**：需先定位粉笔事考的 examcatid |
| 北京（label3 止于 2023）、西藏（止于 2019） | ❌ 粉笔"省考"分类下缺 | 需换分类或换来源 |

### 6.2 已验证的抓取链路（本机实测）

```
1. 卷清单    GET tiku.fenbi.com/api/xingce/papers/v2?labelId=L&toPage=P&pageSize=15&examcatid=E
             → 717 套卷（2008–2027），labelId 0–32 覆盖国考+31 省
2. 卷内题号  GET /api/xingce/papers/{paperId}/sheet
             → questionIds[] + chapters[]（模块/题量/建议用时/分值）
3. 题目全文  GET /api/xingce/solutions?ids=...（20 题 ≈ 28KB）
             → content(HTML) / material / accessories[0].options / correctAnswer.choice
               / solution(HTML) / source / keypoints[] / questionMeta
4. 图片      content 与 solution 里的 <img>，域名 fb.fbstatic.cn / fb.fenbike.cn
```

**关键点：全链路只读，不需要创建练习，不污染账号历史。**

### 6.3 目标年份清单（已确认）

| 年份 | 套数 | 明细 |
|---|---:|---|
| 2027 | 9 | 国考 3（副省/地市/执法）、浙江 3（A/B/C）、广东 1、四川 1、天津 1 |
| 2026 | 32 | 国考 3 + 上海、云南、内蒙、吉林、四川、天津、宁夏、安徽、山西、广东、广西、新疆、江西、河北、河南、浙江 3、海南、湖北、湖南、甘肃… |
| 2025 | 39 | 国考 3 + 上海 2、云南、内蒙、四川、天津、宁夏、安徽、山东、山西、广东、广西、新疆 2、江苏 3、江西、河北、河南、浙江 3… |

**合计 80 套**（已去重、已排除"模拟"、已确认无申论混入）。

### 6.4 建议执行顺序

1. 先拉 `Yym11345/xingce-tiku-deploy` 的 `data/` 与 `90-图片/` 做**基线**（2025/2026 直接到位，省掉 70% 工作量）
2. 用已验证的 API 链路抓 **2027 的 9 套 + 2026 缺的省**
3. 单独摸清**事业编**的 examcatid 与题库入口，再批量抓
4. 用 `qid` 做跨源去重（粉笔 qid 与 ERRRC 的 qid 同源，可直接比对）
5. 图片按 `qid/题号` 命名本地化，公式图与题目图分目录
