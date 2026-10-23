"""演示数据种子: 生成约两个月有真实感的中文卡片。

用法(在 backend/ 下):
    python scripts/seed_demo.py            # 追加生成
    python scripts/seed_demo.py --wipe     # 先清空卡片/标签/向量再生成
    python scripts/seed_demo.py --days 45  # 自定义跨度

生成后若向量服务可用,自动重建 RAG 索引。
"""

import argparse
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app.database import SessionLocal, engine  # noqa: E402
from app.models import Card, Tag  # noqa: E402
from app.models.associations import card_tag  # noqa: E402

random.seed(20261024)

TODAY = datetime.now().replace(hour=21, minute=0, second=0, microsecond=0)
START = TODAY - timedelta(days=60)

# ---------------- 情绪权重(真实分布: 平静/平淡多,愤怒少) ----------------
MOOD_POOL = [
    ("开心", 16), ("平静", 18), ("平淡", 14), ("感动", 5),
    ("疲惫", 12), ("焦虑", 13), ("低落", 8), ("愤怒", 3),
]
MOODS = [m for m, _ in MOOD_POOL]
WEIGHTS = [w for _, w in MOOD_POOL]

# ---------------- 心情卡模板: 散文抒情风(国内外气质兼收,写"我"的生活) ----------------
MOOD_TPL = {
    "开心": [
        "晚风替我把汗吹干的那一刻,忽然原谅了这整周的疲惫。三公里不多,但路灯一盏一盏往后退的样子,像世界在为我让路。",
        "mentor 说我的接口文档比正式员工写得还清楚。我没吭声,心里却像有人往湖面投了一把碎金子,晃了一下午。",
        "和妈妈视频,她把枸杞拿给邻居看:「我儿子买的。」她说话时眉毛挑得很高,我在屏幕这头笑出了声。",
        "引用角标终于跳出来的那一秒,流式的回答还在一个字一个字地落,像檐前的雨终于接进了自家的缸。三个月了,值了。",
        "下班路上随机播放到高中常听的那首歌,前奏一起,十七岁的晚自习、风扇声和粉笔灰一起涌回来。我跟着哼了一路,不觉得丢人。",
        "和小吴吃赣菜,辣得两个人直吸气,眼泪汪汪还在笑。有些友谊不用维护,一顿辣就全回来了。",
        "PPT 大纲一次过,老师只改了两个错别字。走出办公楼时天还亮着,云是薄荷色的——原来顺利的一天,连云都换颜色。",
        "体重轻了一公斤。大概率是秤坏了,但今晚我选择相信秤。",
        "秋招群里有人发offer截图,我竟没有酸,只是替他高兴。原来自己也在慢慢长出从容,这比offer稀有。",
    ],
    "平静": [
        "傍晚沿河走,水面平得像一块没有心事的玻璃。我也跟着平了——不是空的平,是把褶皱一页页熨过去的那种平。",
        "整理完这周的卡片才明白,记录本身就是冥想:写下来的那一刻,情绪就被安放好了,不再追着我跑。",
        "读完《卡片笔记法》最后两章,茶凉了半盏。没有波澜,像退潮后的沙滩,每一个脚印都清晰,且不必急着抹平。",
        "晚上十点的小区,静得能听见自己的脚步。原来安静不是没有声音,是声音都退到了很远的地方站岗。",
        "换了晒过太阳的床单。躺下去的瞬间,整个白天都变得可以原谅。",
        "雨天改bug,雨声敲在窗外,我敲在键盘上,两边的节奏慢慢合上了拍。专注原来是一种合谋。",
        "给自己煮了碗西红柿鸡蛋面,咸淡刚好。成年人的圆满,有时候就只是一碗刚刚好的面。",
        "河水不争先,争的是滔滔不绝。今晚把这句话抄在卡片上,当作给自己的按语。",
    ],
    "平淡": [
        "又是差不多的一天:上班,吃饭,写卡片。可纪伯伦说,美是想做自己的渴望。那么平淡,大概就是我已经短暂成为自己的证据。",
        "没什么特别的事发生。但既然来了,就在时间的账本上,轻轻记一笔「今日无事」。",
        "通勤地铁上背了二十个单词,然后发呆到站。发呆也不算浪费——里尔克说,我们要在无所事事中学会等待。",
        "食堂的糖醋里脊和上周一个味儿。生活的底色就是这样,偶尔换盏灯,不换菜。",
        "开了两个不痛不痒的会。散会时夕阳正好斜进走廊,我站了两秒才走。",
    ],
    "感动": [
        "老爸不会打字,发来六十秒语音,五十八秒是琐事,最后两秒说:「照顾好自己。」我把那两秒听了很多遍。",
        "翻到实习第一周写的卡片,那时连git都用不利索。忽然很想穿过屏幕拍拍那个人的肩:你比你以为的,走得远多了。",
        "深夜改论文格式,室友一言不发,把一瓶热牛奶放在我桌角。有些关心不走语言,走温度。",
        "看到一句话:「你不是拖延,你只是害怕开始之后的不完美。」像有人在黑屋子里替我按了灯。",
        "妈妈学会发语音后,每天一条「记得吃饭」。从前嫌她啰嗦,现在把这些语音当成了饭前的汤。",
    ],
    "疲惫": [
        "连轴转了九小时,眼睛发酸,地铁上差点坐过站。疲惫到极点时人反而清醒:原来我是这样,一寸一寸把自己花出去的。",
        "ERP库存模块的需求文档自相矛盾,改了一天。有些累不是身体给的,是荒谬给的。",
        "秋招网申填到第四家,每家都把同样的信息重新问一遍。像西西弗斯,只是我的石头叫「个人信息」。",
        "连加三天班,下班时天黑透了。路口煎饼摊的灯亮着,那一刻它不是我哥,是灯塔。",
        "开题材料改到第四版。累到极处反而生出一种平静:反正今晚只属于这一版。",
    ],
    "焦虑": [
        "同门两个offer了,我的简历还在改。比较是偷走快乐的贼,可这个贼今晚住进了我的房间,我数着它的脚步声到两点。",
        "明天的部门分享还没背熟,心跳快得像在替我预演。把稿子又读了一遍——焦虑是没用完的认真,我先收着。",
        "实习和毕设两头烧。忽然想到,火焰最怕的不是风,是同时被要求照亮两个房间。",
        "把答辩可能被问的问题列了一遍,越列越多。列到第十一题时停笔:恐惧擅长繁殖,而清单是它的产房。",
        "半夜醒了,脑子里全是向量库的维度。索性起来记下——既然睡不着,就让焦虑交点作业。",
        "热榜上又是别人的项目。我的还在本地跑着,像深夜自习室里唯一亮着的灯。灯不急,灯只是亮着。",
    ],
    "低落": [
        "投出的简历又沉了一个。已读不回最磨人——它甚至不肯给你一个可以恨的答案。",
        "今天没什么劲。代码写不动,书看不进。允许自己摆一晚,低落不是故障,是系统在省电。",
        "天阴了一整天,心情也跟着蒙蒙的。可《雨天的书》里说,阴天自有阴天的慈悲——它逼你慢下来,听自己。",
        "觉得自己进度好慢,别人都在跑。但跑步的人都知道:配速是自己定的,跟跑只会乱呼吸。",
        "和本科室友视频,大家都散在天涯。挂断后忽然明白:想念不是病,是心还在为那些日子保留座位。",
    ],
    "愤怒": [
        "需求改到第五版,又改回第一版。产品经理一句「再看看」,差点把我点着。深呼吸——愤怒是封信,别用寄的,先存草稿。",
        "线上配置被人改错,查了三小时。气得不是三小时,是「为什么不吱一声」。信任的裂缝,都是从沉默开始的。",
        "排队二十分钟,到我时鸡没了,只剩辣椒。今天的怒火很具体,具体到一块鸡。也好,总比抽象的怒火容易消化。",
        "会议拖堂四十分钟,议而未决。散会时我把笔按得很重。有些愤怒要写下来,写下来它就从火变成了字,烫不着人了。",
    ],
}

# ---------------- 知识卡模板 ----------------
KNOW_TPL = [
    ("RAG", "RAG 的核心是把「检索」和「生成」解耦:先从知识库里捞回 top-k 片段,再让 LLM 基于片段作答。检索质量决定了上限,生成只是守住了下限"),
    ("RAG", "向量检索的相似度用余弦还是 L2?embedding 归一化之后两者等价,所以很多库默认切 L2,不用纠结"),
    ("RAG", "引用溯源的实现:检索时保留卡片 id 和分数,拼 prompt 时给片段编号,让模型在句尾标 [1][2],前端把角标映射回卡片"),
    ("RAG", "MMR(Maximal Marginal Relevance):每次选一个「与查询相关 × 与已选不重复」的文档,公式 λ·rel − (1−λ)·max_sim,λ 取 0.7 比较稳"),
    ("MySQL", "MySQL 8 的 FULLTEXT 配 ngram parser 可以做中文全文检索:ngram_token_size=2,二元切分,不需要分词库。布尔模式里短词天然被 ngram 覆盖"),
    ("MySQL", "EXPLAIN 里 type 从好到坏:system > const > eq_ref > ref > range > index > ALL。出现 ALL 且行数大就要警惕了"),
    ("MySQL", "联合索引最左前缀:(a,b,c) 只查 b 时不走索引;但 where a=? and c=? 可以用到 a 的部分"),
    ("Python", "SQLAlchemy 2.0 的 select() 风格:db.scalars(select(Card).where(...)) 返回 ScalarResult,遍历直接拿 ORM 对象"),
    ("Python", "FastAPI 的 Depends(get_db) 模式:生成器依赖在请求结束后自动 close,比 try/finally 干净"),
    ("Python", "Python 的 heapq 是最小堆,取 top-n 最大用 heapq.nlargest(n, iter, key=...),比 sort 全排省"),
    ("Vue", "Vue3 的 defineProps 编译期宏,不需要 import;但一个组件只能调一次,拆开用会直接报错"),
    ("Vue", "v-model 在组件上的本质:modelValue prop + update:modelValue emit,自定义修饰符走 modelModifiers"),
    ("Vue", "CSS 变量做主题切换:在 :root[data-theme=dark] 重定义一组 --bg/--ink,组件只引用变量,切换零成本"),
    ("AI", "Embedding 的本质:把离散的词/句映射到稠密向量空间,语义近 → 距离近。中文小模型场景 bge-m3 是性价比之王"),
    ("AI", "温度参数:低温度分布更尖(稳定但呆板),高温度更平(多样但容易跑偏)。情绪标注这种分类任务用低温"),
    ("AI", "本地跑 4B 量化模型的显存估算:Q4_K_M 大约是参数量×0.55GB,8G 显存的卡能舒服地跑 7B-Q4"),
    ("读书", "《卡片笔记写作法》:卢曼的 Zettelkasten 核心不是收藏而是链接——每张卡片只写一个想法,并且必须和至少一张旧卡建立联系"),
    ("读书", "《原子习惯》的四定律:让提示显而易见、让渴望有吸引力、让行动轻而易举、让奖励令人满足。我记录心情本质上是第一条和第四条"),
    ("读书", "《被讨厌的勇气》:课题分离——别人怎么评价我是别人的课题,我只负责把我的课题做好。今晚被 leader 批了之后需要这条"),
    ("心理", "CBT 的 ABC 模型:触发事件 A 不直接导致情绪 C,中间隔着信念 B。改变 B 才是关键:「必须一次通过」改成「这次不过就当模拟」"),
    ("心理", "情绪粒度(emotional granularity):能精确命名情绪的人,情绪调节能力更强。所以心情卡的 8 个标签不是花架子,是训练"),
    ("面试", "HTTP 状态码常考:301 永久重定向(浏览器缓存)、302 临时、304 协商缓存命中、401 未认证、403 已认证但无权限"),
    ("面试", "进程线程协程:进程是资源分配单位,线程是调度单位,协程是用户态调度的轻量线程。Python 的 asyncio 是事件循环 + 协程"),
    ("生活", "番茄工作法的真相:25 分钟不重要,重要的是「记录中断」。每次想摸手机就画一笔,一天下来触目惊心"),
    ("灵感", "产品想法:能不能把每日回顾做成「时间浪」——旧卡片像贝壳一样被浪冲上岸,用户捡到就是缘分。记下来,毕设的 M5 就这么设计"),
    ("灵感", "漫步功能的slogan:「不预设目的地,让卡片自己带路」。感觉可以写进论文的产品设计章节"),
    ("复盘", "实习第一周复盘:最大的坑是不敢问。其实问一句能省两小时,「卡住超过 30 分钟就求助」应该写成铁律"),
    ("复盘", "毕设进度盘点:M1 卡片完成,M2 搜索卡在 ngram 索引,M3 RAG 还没动工。按这个速度开题演示只能跑核心环,明天把 M2 啃下来"),
]

TAGS_FOR_MOOD = [
    ["实习"], ["毕设"], ["秋招"], ["跑步"], ["生活"], ["朋友"], ["家人"], ["考公"],
    ["实习", "复盘"], ["毕设", "复盘"], ["秋招", "焦虑"], ["跑步", "健康"], ["生活", "灵感"],
    [], ["生活"], ["实习", "生活"],
]
TAGS_FOR_KNOW = [
    ["RAG", "AI"], ["MySQL"], ["Python"], ["Vue"], ["AI"], ["读书"], ["心理"], ["面试"],
    ["毕设", "AI"], ["复盘"], ["灵感", "毕设"], ["生活"],
]

# 时间段分布: 早晨 8%, 午间 15%, 傍晚 22%, 夜间 45%, 深夜 10%
TIME_SLOTS = [(8, 0.08), (13, 0.15), (19, 0.22), (22, 0.45), (1, 0.10)]


def rand_time(day: datetime) -> datetime:
    r = random.random()
    acc = 0
    hour = 22
    for h, w in TIME_SLOTS:
        acc += w
        if r <= acc:
            hour = h
            break
    return day.replace(hour=hour, minute=random.randint(0, 59), second=random.randint(0, 59))


def pick_day_type(d: datetime) -> float:
    """工作日 0.86 概率有卡,周末 0.6;毕设冲刺期(10月)更高。"""
    p = 0.6 if d.weekday() >= 5 else 0.86
    if d.month == 10:
        p += 0.1
    return p


def generate() -> list[Card]:
    cards = []
    used_mood = {m: 0 for m in MOODS}
    cur = START
    while cur <= TODAY:
        if random.random() < pick_day_type(cur):
            n = random.choices([1, 2, 3, 4, 5], weights=[30, 34, 20, 11, 5])[0]
            day_cards = []
            for _ in range(n):
                is_mood = random.random() < 0.56
                if is_mood:
                    mood = random.choices(MOODS, weights=WEIGHTS)[0]
                    pool = [t for t in MOOD_TPL[mood]]
                    content = random.choice(pool)
                    tags = random.choice(TAGS_FOR_MOOD)
                    day_cards.append((True, content, mood, tags))
                else:
                    cat, content = random.choice(KNOW_TPL)
                    tags = [cat]
                    if random.random() < 0.35:
                        extra = random.choice([t for ts in TAGS_FOR_KNOW for t in ts if t not in tags])
                        if extra:
                            tags.append(extra)
                    # 知识卡偶尔加一句自己的注解,更像真人
                    if random.random() < 0.3:
                        content += random.choice([
                            " ——这条明天再读一遍",
                            " (下午试了,确实)",
                            " 老师的 PPT 里也强调了这点",
                            " 记下来防止下次再踩",
                            " 这条可以直接进论文的方法章",
                        ])
                    day_cards.append((False, content, None, tags))
            for is_mood, content, mood, tags in day_cards:
                card = Card(
                    type="mood" if is_mood else "note",
                    content=content,
                    mood=mood,
                    created_at=rand_time(cur),
                    updated_at=rand_time(cur),
                )
                card._seed_tags = tags  # type: ignore[attr-defined]
                cards.append(card)
                if mood:
                    used_mood[mood] += 1
        cur += timedelta(days=1)
    return cards


def wipe(db) -> None:
    """清空卡片、标签、关联(以及对话/消息/洞察报告表,如有)。"""
    from app.database import Base

    db.execute(card_tag.delete())
    db.execute(Card.__table__.delete())
    db.execute(Tag.__table__.delete())
    # 先删子表(message 有 FK 指向 conversation),再删父表
    for table in ("message", "conversation", "insight_report"):
        if table in Base.metadata.tables:
            db.execute(Base.metadata.tables[table].delete())
    db.commit()
    print("已清空: card / tag / card_tag / message / conversation / insight_report")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wipe", action="store_true", help="先清空数据")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        if args.wipe:
            wipe(db)
        existing = db.scalar(select(Card.id).limit(1))
        if existing is not None and not args.wipe:
            print("已有卡片数据,跳过生成(用 --wipe 清空后重跑)")
        else:
            cards = generate()
            tag_cache: dict[str, Tag] = {}
            for card in cards:
                for name in card._seed_tags:  # type: ignore[attr-defined]
                    if name not in tag_cache:
                        tag = db.scalar(select(Tag).where(Tag.name == name))
                        if tag is None:
                            tag = Tag(name=name)
                            db.add(tag)
                            db.flush()
                        tag_cache[name] = tag
                    card.tags.append(tag_cache[name])
                db.add(card)
            db.commit()
            mood_n = sum(1 for c in cards if c.type == "mood")
            print(f"已生成 {len(cards)} 张卡片(心情 {mood_n} / 知识 {len(cards) - mood_n})")
    finally:
        db.close()

    # 重建向量索引(如果 RAG 模块可用)
    try:
        from app.services import rag_service

        db = SessionLocal()
        n = rag_service.rebuild_index(db)
        db.close()
        print(f"向量索引已重建: {n} 条")
    except Exception as e:  # noqa: BLE001
        print(f"向量索引跳过: {e}")


if __name__ == "__main__":
    main()
