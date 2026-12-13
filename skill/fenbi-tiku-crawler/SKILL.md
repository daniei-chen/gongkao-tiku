# 粉笔题库抓取与导出 Skill

> 一套把**粉笔（fenbi.com）行测/申论真题**完整导出为本地 Markdown + 图片库的可复用流程，附带**申论标准文章/范文**的采集方案。
> 全部走**只读 API**，不创建练习、不写账号历史、不触发做题记录。

---

## 一、能力边界

| 能做 | 不做 |
|---|---|
| 拉取全部试卷清单（行测 700+ 套、申论 250+ 套） | 不做题、不交卷、不生成练习记录 |
| 拉取整卷题目全文（题干 / 材料 / 选项 / 答案 / 官方解析 / 考点 / 全站正确率） | 不修改题库内容 |
| 本地化全部配图（题目图 + 公式图），断网可看 | 不分发、不商用 |
| 导出为规范化 Markdown（原卷 + 参考答案及解析） | — |
| 采集申论素材（人民日报评论、半月谈、求是） | — |

---

## 二、鉴权（最关键的一步）

粉笔的题库域是 `tiku.fenbi.com`，登录态在 `www.fenbi.com` 下。**跨子域请求必须显式带上凭据**，否则返回 `453 无效DeviceSid`。

```js
// ✅ 正确
fetch(url, { credentials: "include" })

// ❌ 错误：默认 same-origin，不带 cookie
fetch(url)
```

**通用参数串**（所有接口都要带，缺一可能 400/453）：

```
app=web&kav=131&av=139&hav=128&version=3.0.0.0&gav=2&apcId=0&deviceId=v1_<你的deviceId>
```

`deviceId` 可从浏览器 `localStorage` / 请求头里取，形如 `v1_35nq5d09hk568_c395`。

---

## 三、行测接口清单（已实测）

| 用途 | 接口 |
|---|---|
| 试卷清单 | `GET /api/xingce/papers/v2?labelId={0-32}&toPage={0..N}&pageSize=15&examcatid={考试ID}` |
| 卷内题号 | `GET /api/xingce/papers/{paperId}/sheet` |
| 题目全文 | `GET /api/xingce/solutions?ids={逗号分隔，建议 ≤25}` |
| 题目统计 | `GET /api/xingce/question/meta?ids={ids}` |
| 练习报告 | `GET /api/xingce/exercises/{exerciseId}/report/v2` |

### labelId 映射（地区标签，实测 0–32 有效）

```
0=推荐(按当前考试地区)  1=国考   2=当前省  3=北京   4=福建   5=甘肃   6=广东   7=广西
8=贵州   9=海南   10=河北  11=河南  12=黑龙江 13=湖北  14=湖南  15=吉林  16=江苏
17=江西  18=辽宁  19=内蒙古 20=宁夏  21=青海  22=山东  23=山西  24=陕西  25=上海
26=四川  27=天津  28=西藏  29=新疆  30=云南  31=浙江  32=重庆
```

> `labelId ≥ 33` 返回空（深圳市考/广州市考/选调等在特定 `examcatid` 下才出现）。

### 数据结构要点

```jsonc
// papers/v2 → list[]
{
  "id": 6050980,              // paperId
  "name": "2026年安徽省公务员录用考试《行测》题（网友回忆版）",
  "date": "2026-03-15",
  "exercise": { "key": "1_1_431m26p", "id": 4397402329 },
  "paperMeta": { "difficulty": 0 }
}

// papers/{id}/sheet
{
  "name": "...", "paperId": 6050980, "questionCount": 125, "time": 7200,
  "chapters": [{ "name": "政治理论", "questionCount": 15, "presetScore": 12, ... }],
  "questionIds": [17934106, ...]
}

// solutions → 数组
{
  "id": 17934106,
  "content": "<p>题干 HTML</p>",
  "material": { "id": 123, "content": "<p>材料 HTML</p>" } | null,
  "accessories": [{ "options": ["选项A文本","B","C","D"], "type": 101 }],
  "correctAnswer": { "choice": "3", "type": 201 },
  "solution": "<p>官方解析 HTML</p>",
  "source": "2026年安徽省...第1题",
  "difficulty": 3,
  "keypoints": [{ "id": 842228, "name": "重要会议讲话" }],
  "questionMeta": { "correctRatio": 72.79, "mostWrongAnswer": { "choice": "2" } }
}
```

### ⚠️ correctAnswer.choice 是 **0 基下标**

| choice | 答案 |
|---|---|
| `"0"` | A |
| `"1"` | B |
| `"2"` | C |
| `"3"` | D |
| `"0,1,2,3"` | ABCD（多选题，逗号分隔） |

**这是最容易搞错的地方**：`choice="0"` 不是"未作答"，是 A。验证方法：取 `solution` 末尾的「故正确答案为 X」与 choice 对照，实测 716/734 命中 0 基。

---

## 四、申论接口清单（已实测）

| 用途 | 接口 |
|---|---|
| 试卷清单 | `GET /api/shenlun/papers/v2?labelId=0&toPage={N}&pageSize=15&examcatid={ID}` |
| 卷内结构 | `GET /api/shenlun/papers/{paperId}/sheet` |
| 题目全文 | `GET /api/shenlun/solutions?ids={ids}` |

- 申论只有 `labelId=0` 有数据（不像行测有 0–32 的地区标签）
- 返回里混有「行测申论联合模考大赛」「预测卷」，按名字过滤 `/模考|大赛|预测|模拟/`
- `sheet.chapters` 形如 `[{"name":"注意事项"},{"name":"给定材料"},{"name":"作答要求"}]`，`questionCount` 通常是 3–5

---

## 五、抓取流程（推荐实现）

### 5.1 一次 evaluate 抓完整卷

在浏览器控制台 / 自动化工具里跑，**一次抓一卷**（125 题 ≈ 190KB）：

```js
(async () => {
  const PID = 6050980;
  const B = "app=web&kav=131&av=139&hav=128&version=3.0.0.0&gav=2&apcId=0&deviceId=YOUR_DEVICE_ID";
  const g = async (p) => {
    for (let i = 0; i < 3; i++) {
      try {
        const r = await fetch("https://tiku.fenbi.com" + p + (p.includes("?") ? "&" : "?") + B,
                              { credentials: "include" });
        const t = await r.text();
        if (r.status === 200) return JSON.parse(t);
        if (r.status === 404) return { __nf: true };
      } catch (e) {}
      await new Promise(r => setTimeout(r, 500));
    }
    return null;
  };

  const sh = await g("/api/xingce/papers/" + PID + "/sheet");
  if (!sh || sh.__nf) return JSON.stringify({ pid: PID, error: "sheet" });

  const ids = sh.questionIds;
  let all = [];
  for (let i = 0; i < ids.length; i += 25) {
    const sols = await g("/api/xingce/solutions?ids=" + ids.slice(i, i + 25).join(","));
    if (!sols || sols.__nf) return JSON.stringify({ pid: PID, error: "solutions", partial: all.length });
    all = all.concat(sols);
    await new Promise(r => setTimeout(r, 120));
  }
  return JSON.stringify({ pid: PID, sheet: sh, questions: all });
})()
```

### 5.2 批量抓取

- 一次 evaluate 抓 **2–3 卷**（返回 ~400–600KB，稳定）
- 断点续传：每卷落盘 `raw/{paperId}.json`，已存在则跳过
- 限速：批内 `solutions` 之间 120ms，卷间 100ms
- 实测速度：**约 1.4 秒/卷**（2 卷/批）

### 5.3 图片本地化

图片域名：`fb.fbstatic.cn`、`fb.fenbike.cn`，**无需 cookie 即可下载**。

| 类型 | URL 形态 | 本地命名 |
|---|---|---|
| 公式图 | `https://fb.fbstatic.cn/api/planet/accessories/formulas?latex=XXX` | `formula_{md5(latex)[:16]}.png` |
| 题目图 | `https://fb.fbstatic.cn/.../{hash}.png` | 保留原始文件名 |

- 12 线程并发下载，实测 204 张约 15 秒
- 全局缓存去重（同一公式在多题出现只下一次）
- 相对路径写 `images/xxx.png`

---

## 六、Markdown 导出规范

### 原卷

```markdown
# {卷名}

> 共收录 **{N}** 道试题（自动解析自粉笔题库结构，含题干、选项与全部配图）。

---

## {模块名}

**1.** {题干}

  - **A.** {选项}
  - **B.** {选项}
  - **C.** {选项}
  - **D.** {选项}

### 综合材料

{材料正文}

**106.** {题干}
```

### 参考答案及解析

```markdown
# {卷名} · 参考答案及解析

> 题量 **125** 题｜建议用时 **120** 分钟｜数据来源：粉笔题库官方解析

## 一、答案速查

| 题号 | 答案 | 题号 | 答案 | … |

## 二、逐题解析

### 第 1 题

答案 **C**｜难度 3｜全站正确率 72.8%｜考点 重要会议讲话

{官方解析}
```

### 图片处理

- 题干 / 选项 / 解析里的 `<img>` 一律 **inline 转 Markdown**，保证「图与题一一对应」
- 不要抽成「附图」列表（会丢失图在原文中的位置，图形推理题尤其致命）

---

## 七、申论素材与范文采集

### 7.1 标准文章源

| 来源 | 入口 | 说明 |
|---|---|---|
| 人民日报·评论 | `http://opinion.people.com.cn/GB/8213/49160/index.html` | 申论大作文最经典范本 |
| 人民网·观点 | `http://opinion.people.com.cn/` | 时评合集 |
| 半月谈 | `http://www.banyuetan.org/pl/` | 评论员文章 |
| 求是网 | `http://www.qstheory.cn/` | 理论文章 |
| 光明网·时评 | `https://guancha.gmw.cn/` | 补充 |

### 7.2 采集要点

1. **只取正文**：标题 + 作者 + 日期 + 正文段落，去掉导航/推荐位
2. **按主题打标**：改革发展 / 民生治理 / 科技创新 / 文化自信 / 生态文明 / 乡村振兴 / 基层治理
3. **存成卡片**：

```markdown
# {标题}

> 来源：{媒体}｜{日期}｜主题：{主题标签}

## 核心观点
- {论点1}
- {论点2}

## 可用金句
> {原句}

## 可用素材
- {案例/数据}

## 原文
{正文}
```

4. **RSS 化**：`rsshub.app/people/opinion` 之类可定时抓，避免反爬

### 7.3 申论范文库

- 粉笔 `shenlun/solutions` 返回的 `solution` 字段即**官方参考答案**（含采分点）
- 中公/华图的范文站可作补充，但注意版权，只做本地学习引用

---

## 八、踩坑清单

| 坑 | 现象 | 解法 |
|---|---|---|
| 跨子域不带 cookie | `453 无效DeviceSid` | `credentials: "include"` |
| choice 编码 | 答案表出现 `0` | 0 基下标，`"0"`=A |
| 多选 | `choice="0,1,2,3"` | 逗号分隔，拆开映射 |
| 无效 examcatid | 静默回退到默认考试 | 不要靠「非默认即有效」判断，用 labelId |
| 图片抽成附图 | 图形推理题图错位 | inline 转 Markdown |
| 页面 DOM 抓取 | 125 题整页渲染会冻结 | 走 API，不要爬 DOM |
| `papers/{id}/questions` | 404 | 正确端点是 `papers/{id}/sheet` |
| `papers/{id}/solutions` | 404 | 只能用 `solutions?ids=` |
| `exercises?paperId=` | 405 | 该端点只支持 POST，且会创建练习，别用 |
| 页面上做题页导航 | 超时 / frame 卡死 | 只读 API，不导航到 `spa.fenbi.com/ti/exam` |

---

## 八点五、导出与 AI 评测

抓完卷子只是原料，下面两步把它变成可用的评测数据集。

### 8.5.1 导出纯题面 `export_quiz.py`

```bash
python scripts/export_quiz.py "2027-真题套卷/国考/01-副省级/xxx.md" data/quiz/gk_fs.json
```

输出 `{"paper":"...","count":135,"questions":[{"n":1,"stem":"...","options":[{"letter":"A","text":"..."}],"chapter":"政治理论","material":"..."}]}`，**剔除答案与解析**。

三个易踩的解析细节：

| 细节 | 说明 |
| :--- | :--- |
| 材料作用域 | 材料只对**紧邻其后的连续题**有效；实现用 `fresh_mat` 标记，遇到题目即消费掉，避免上一段材料污染后续所有题 |
| 章节归属 | 先扫一遍记录 `## 章节名` 的行号，再对每题取「≤ 该题行号的最后一个章节」；不要按章节出现次序硬配题号 |
| 选项缩进 | 兼容 `  - **A.**`（两空格）与 `- **A.**`（无缩进）两种写法：`^\s*-\s\*\*([A-F])\.\*\*` |

### 8.5.2 评分 `score.py`

```bash
python scripts/score.py \
  --paper "2027-真题套卷/国考/01-副省级/参考答案及解析.md" \
  --answers data/ai_answers/gk_fs_deepseek.json \
  --quiz data/quiz/gk_fs_std.json \
  --out AI实战/gk_fs_deepseek.score.json
```

答案提取兼容三种格式：

1. **答案速查表格**：`| 1 | D | 25 | B | …`（一行 5 对，用 `finditer` 逐对取）
2. **选项标注**：`- **A.** xxx ✅`
3. **显式答案行**：`**答案**：C`

`--quiz` 只用于补章节归属，没有也能跑（只是模块统计会归到"未分章"）。

输出含：总分、模块得分表、错题号与「模型答案 / 正确答案」对照。

### 8.5.3 评测口径

同一套卷、同一输入（只题干 + 四选项）、同一评分。**被测模型不得读取 `参考答案及解析.md`**。记录项：得分、各模块正确率、错题号、用时、盲猜区间。

---

```
{年份}-真题套卷/
  {地区}/
    {卷名}.md                     # 原卷
    参考答案及解析.md              # 答案速查 + 逐题官方解析
    参考答案及解析（实测复盘版）.md # 若有人工复盘记录则保留
    images/                       # 本地配图
```

---

## 十、合规声明

全部内容来自公开题库的只读接口，仅供个人备考学习与研究使用。真题与解析著作权归原出题机构及题库平台所有，请勿商用或二次分发。
