# 五阶反身剖析：A Modest Proposal (Jonathan Swift, 1729)

- 来源：粘贴文本（text，19,492 字符）
- 模型：claude_cli
- 状态：done　反身审计轮数：2

> **阶次结构判定**：Order 4 (reflexive, through irony) and order 1 (staged, self-undermining mock proof) are explicit and dominant; order 2 is implicit (located causal chains, no loops); order 3 is only thinly implicit (an ironic parody of learning from failure).

## 综合

- **总览**：A Modest Proposal (Swift, 1729) is satirical literature written in the form of a policy pamphlet. A 'projector' persona argues, in calm cost-benefit language, that 100,000 poor Irish one-year-olds be sold each year as food for the rich. The text is strongest at two orders. At order 1 it stages a detailed mock proof: exact subtraction, prices, authorities and six numbered advantages. At order 4 its irony turns against the goal of 'usefulness to the publick', against those who define the problem, and against the complicity of landlords, England and the readers' own 'we'. The two orders depend on each other. The proof's arithmetic is valid while its premise, that a child's value is its market yield, is false, and that gap is how the satire works. Order 2 is only implicit. The text supplies located causal chains, such as the starvation–strength trap, distraint of any new asset, misery 'intailed' across generations and shopkeeper collusion, but it never closes them into loops. Order 3 is thin and ironic: the persona switches strategy after despair and sets revision conditions he has already rigged. No order is absent, but presence falls sharply between the explicit poles and the implicit middle. The key cross-order finding is that every order converges on one variable the text names and never works on: the 'hearty and sincere attempt' of those with power (para 30). The text's reflexivity also stops at its own standpoint. Its blame on women, consumers and Catholics, and its speaking for the poor, go unaudited. The two-round iteration corrected a misreading at order 3 and a narrowed thesis at order 1, then converged.
- **阶次结构判定**：Order 4 (reflexive, through irony) and order 1 (staged, self-undermining mock proof) are explicit and dominant; order 2 is implicit (located causal chains, no loops); order 3 is only thinly implicit (an ironic parody of learning from failure).

##### 五阶矩阵

| 阶次 | 原文在场判定 | 文本强度 | 关键发现 |
|---|---|---|---|
| 0 | 显性 | 0.85 | A mixed genre: a policy-pamphlet surface over satirical literature with a political-critical aim (文学 0.45, 评论/观点 0.3, 政策/规划 0.15, 社会科学 0.1). Getting the genre right is decisive. Read at face value as policy, order 4 collapses and only order 1 remains. |
| 1 | 显性 | 0.75 | The persona's chain is internally exact (200k→170k→120k; 10s−2s=8s; 100,000×10s=£50,000). Its soundness is near zero: it rests on the unstated premise P14 (value = market yield) and on anonymous hearsay, and it refutes itself (it 'prevents infanticide' by infanticide; it aims at depopulation while keeping breeders). The work's implied reductio (P15) is structurally strong but only conditionally sound (0.55). Its two-part indictment, (a) landlords and England devour the poor and (b) Irish luxury, faction, women's 'vanity', cheating shopkeepers, rests on metaphor and unevidenced accusation. |
| 2 | 隐性 | 0.40 | The text gives linear causal sentences that can be assembled into reinforcing traps (labour–strength, para 19; asset lock-in, para 22; intergenerational 'intailing', para 32) and balancing ceilings (distraint, para 22; death as clearance, para 19; shopkeeper collusion, para 29). Run on its own stated causes, the scheme is absorbed: the child becomes distrainable for rent, breeding incentives offset depopulation, and gluts erode the price. Implementers' will is exogenous, and England appears only by allusion. |
| 3 | 隐性 | 0.25 | There is no learning loop, only an ironic outline of one. The persona diagnoses failure correctly as absent will (para 30). He then fixes that will, and England's power, as unrevisable constraints, keeping only options 'full in our own power' with 'no danger in disobliging England' (para 31). This is single-loop, constraint-fixing learning. His revision gates are rigged ('equally innocent') or unreachable ('glympse of hope'). His predictions are never fed back as error signals. |
| 4 | 显性 | 0.75 | The work turns the persona's objective, its definers ('all parties', 'politicians'), its beneficiaries ('persons of quality', 'pleasure to the rich') and its observers (landlords 'devoured', England would 'eat up', 'our country and consciences') into variables. It names its own exclusion rule ('let no man talk to me of'). Its reflexivity stops at its own 'we'. It does not audit calling the poor 'our savages' and 'creatures in humane figure', Catholics 'our most dangerous enemies', or its gendered blame, and it answers for the poor instead of letting them speak. |

##### 跨阶洞见

| 洞见 | 涉及阶次 |
|---|---|
| Order 1 is performed in order to be refuted, and that refutation is the mechanism of order 4. High validity combined with near-zero soundness is the satire's engine. The more exact the arithmetic, the more clearly the false premise (persons as stock) stands out as the real target. Read alone, order 1 would rate the text as bad policy. Read alone, order 4 would miss that the critique works through the precision of calculation rather than through moral statement. | 1、4 |
| Orders 1, 2 and 3 independently converge on the same binding variable, the will of those in power. At order 1, A2's 'utterly impossible' turns out to mean 'not willed' (paras 6 vs 29–30). At order 2, ImplWill is the leverage point the text names but treats as exogenous, without a handle. At order 3, the persona's learning failure consists of fixing exactly that variable. The text diagnoses the cause with precision and then, at every order, refuses to make it something that can be worked on. The satire takes the place of a learning mechanism aimed at will. | 1、2、3 |
| The persona's additive ledger (order 1: six separate 'advantages') is exposed only when order 2 runs the effects together. The same text that promises the squire 'will learn to be a good landlord' (para 14) makes the child 'liable to a distress' for rent (para 22). Some internal contradictions that order 1 finds by logic (depopulation vs breeding) reappear at order 2 as policy resistance. The satire depends partly on the persona's lack of systems thinking. | 1、2 |
| The thinness of order 3 relative to the strength of order 4 is itself a finding. The text knows the remedies (para 29), knows why they fail (no sincere attempt), and can audit the goal. It has no machinery for piloting, observing or revising. Despair ('wearied out', para 31) occupies the place where learning would sit. The reflexive turn is used to shame, not to design an update loop. Order 4 critiques without proposing how things would change. | 3、4 |
| The same blame asymmetry runs through three orders. Order 1 finds P15(b)'s charges against women, town girls and shopkeepers unevidenced. Order 2 can model the foreign-luxury drain (ForLux→Money) only as unquantified. Order 4 identifies the gendered and class shift of responsibility as unaudited by the text. Each order on its own sees only part of the pattern: the work's reflexivity covers rulers but not its own allocation of blame within the speaking 'we'. | 1、2、4 |
| At no order do the poor serve as a source. In order 1, 'ask the parents' (P12) is a loaded challenge. In order 3 it is a rhetorical 'experiment' with a presupposed answer, and all signals come from elite or foreign hearsay. In order 4 it is ventriloquism. Order 0's genre also makes it hard to hear them: the victims are depicted throughout and voiced nowhere. The text's moral force and its silencing of the poor share the same structure. | 0、1、3、4 |
| Order 0's routing decision carries through every later order. Rating order 4 as explicit depends on the reader seeing the irony, so the genre call (satire, not policy) is what keeps orders 1 and 4 apart. A literal reader would see one strong order (1) and no reflexivity. The order structure therefore depends partly on the reader, which order 4 itself names as an observer effect. | 0、1、4 |
| The analysis inherits a frame across orders. Orders 2 and 3 adopt the work's para 29 counter-objective (reduce extraction, raise Work and Money, honest native trade) as their leverage and pilot frame. Only order 4 can see that this objective is itself national, aggregate, and set from a Protestant-nation standpoint. The lower orders stay honest because they label it text-derived and keep their designs in the extensions, but the bias exists. | 2、3、4 |

##### 阶间张力

- Order 1 rates the work's reductio (A10) as structurally strong (validity 0.8). Its soundness falls to 0.55 once the same evidentiary standard used against the persona's figures is applied to the work's own descriptive premises ('devoured', 'eat up', women's 'vanity'). The satire mocks unsupported computation while making unsupported accusations.
- Order 1 treats the persona's 'advantages' as valid deductions inside a false frame. Order 2 shows that several of them cannot hold together dynamically: the squire's kindness vs distraint, breeding vs depopulation, profit vs glut. Even granted P14, the plan defeats itself.
- Order 2 identifies ImplWill as the binding leverage point. Order 3 shows the text treating it as a fixed parameter. The text's systems diagnosis and its learning response point in opposite directions.
- Order 4 credits the text with explicit reflexivity about goals and observers. The same order finds that the reflexivity excludes the text's own 'we', sectarian framing and gendered blame. The text is reflexive about rulers and not about itself.
- Order 3's verdict, that the persona wrongly fixes the power structure including England, conflicts with the text's own order-4 move. The 'no danger in disobliging England' constraint (para 31) is also the work's ironic pointer to the frame it cannot openly discuss. The same line is both a learning failure and a reflexive signal.
- The para 29 list is used at order 1 as the anchor of the author's sincere counter-argument, at order 2 as a leverage map, and at order 4 as a standpoint-bound and partly misogynist frame. Whether it is Swift's voice or persona colouring changes the result at every order and remains unresolved.
- The framework scores ironic self-undermining highly at order 4, yet the irony is exactly what keeps the critique from being stated, tested (order 1) or put into practice (order 3).

- **迭代演化**：In round 1 the order-4 audit issued six directives, two of them major. The first major correction overturned order 3's central diagnosis. The earlier reading said the persona 'learned the wrong lesson' by blaming the content of reforms for an implementation failure. That contradicted para 30 and order 1's A2, and it was replaced with constraint-fixing, single-loop learning: the persona diagnoses absent will correctly and then holds it fixed. This moved the satirical point from misattribution to an abdication in the face of power. The second major correction widened order 1's thesis. P15 had addressed only landlords and England. It became a two-part indictment that adds the Irish political nation's complicity (para 29, para 18). That change revealed the gendered and class blame shift, and it led to the soundness of the work's own reductio being lowered from 0.75 to 0.55 and made conditional. Several minor corrections tightened the separation between text and analyst. The analyst-invented 'two dishes vs four dishes' contradiction was deleted. Psalmanazar-as-impostor, the England trade mechanism (EngCurb/R11) and the closure of the despair 'spiral' (L8) were moved into analyst_extensions. ImplWill was split out as exogenous, intergenerational transmission was respecified as a transmitted condition (HeirMis) rather than growth in numbers, and the tithe-emigrants were identified as Dissenters. 'Ask the parents' was reclassified from a data source to a rhetorical device whose answer is supplied, in orders 0 and 3. All orders were re-indexed to one verified 33-paragraph scheme. Throughout, presence ratings and scores stayed stable (1: 0.75, 2: 0.4, 3: 0.25, 4: 0.75), so the order structure was robust and the interpretation was what changed. Two lines of analysis were strengthened: will as the binding variable, and the asymmetric scrutiny of the work's own claims. In round 2 the audit verified all directives, found only disclosed minor residues, added the unaudited 'our savages' and 'creatures in humane figure' frame and the method-level inheritance of the para 29 objective, and declared convergence.

##### 重读问题

| 阶次 | 问题 |
|---|---|
| 0 | Mark every sentence where you think Swift steps partly out of the persona (for example paras 12, 29, 31). Would a reader in 1729 who missed these lines have read a policy pamphlet, and what does that say about how much the satire depends on the reader? |
| 1 | Recompute the persona's figures (paras 6, 7, 14, 23, 28) yourself. Where exactly does the valid arithmetic stop and the false premise begin? Would you hold the work's own claims in para 29 to the same evidential standard? |
| 2 | Follow the scheme's '8s neat profit' (para 14) through para 22's distraint and para 13's glut. Who ends up holding the money, and what does that show about the gap between a list of advantages and how a system actually behaves? |
| 3 | The persona says real reforms may be discussed only on 'some glympse of hope' of a 'hearty and sincere attempt' (para 30). What would count as such a sign, who would observe it, and why does the text never say? |
| 4 | Who is the 'we' in 'our women', 'our shopkeepers', 'our savages' and 'our most dangerous enemies' (paras 10, 21, 29)? Does the satire's indictment reach the speaker's own standpoint, or only the rulers above it? |
| 4 | In para 32 the persona answers for the parents. Is Swift dramatising the silencing of the poor or repeating it? Can a text speak against commodification while still speaking for its victims? |

##### 下一步

- Check order 1's P2 and the soundness of P15(a) against external data: estimates of Ireland's population around 1730 (hearth-money returns), absentee rent remittances, rent levels relative to tenant income, and English restrictions on Irish trade (Woollen Act 1699, Navigation Acts).
- Test P15(b): look for evidence on the scale of Irish imports of foreign luxuries relative to national income, to judge whether the domestic-drain charges against women, consumers and shopkeepers carry any causal weight next to structural extraction.
- Read Swift's A Proposal for the Universal Use of Irish Manufacture (1720) and the Drapier's Letters (1724–25) side by side with para 29. This helps decide whether the 'other expedients', including the misogynist items, are Swift's sincere agenda or persona colouring.
- Read the satire against its parodied genre: William Petty's political arithmetic and contemporary 'projector' pamphlets. Locate which 'computation' conventions are being imitated.
- Examine the Penal Laws and the legal standing of Catholics and Dissenters in 1729 to identify who belonged to the speaking 'we' of para 29 and para 21.
- For comparison of order structure, pair the text with a sincere text that states its limits plainly (for example a modern poverty-policy report). Check whether the framework systematically scores ironic texts higher at order 4.
- Collect reception evidence: early readers who took the pamphlet literally versus those who read it as satire. This tests order 0's routing and the reductio reading in order 1.
- Apply the reductio to present-day practice: compare the 'nation's stock' accounting (para 23) and the 'happily delivered' rhetoric (para 19) with value-of-statistical-life methods and 'economic burden' framings of the poor and the aged, and state where the analogy breaks.


## 零阶 · 体裁与定位

> 固定：类别本身（论域 / 属）　｜　开放：无——只做识别与路由
>
> 这是什么文本？它在玩哪一种理性游戏？各阶的权重如何？


- **标题**：A Modest Proposal: For preventing the children of poor people in Ireland from being a burden on their parents or country, and for making them beneficial to the publick
- **作者**：Jonathan Swift
- **媒介**：文章/随笔
- **Adler 大类**：混合

##### 体裁

| 体裁 | 权重 |
|---|---|
| 文学 | 0.45 |
| 评论/观点 | 0.30 |
| 政策/规划 | 0.15 |
| 社会科学 | 0.10 |

- **主题领域**：Satire of early-18th-century Irish poverty. Its targets are Anglo-Irish landlordism and absentee rents, English economic domination, and the calculating 'projector' style of political arithmetic. It also indicts Ireland's own ruling and consuming classes, who refuse the remedies within their own power: taxing absentees, buying native goods, curbing luxury and vanity, ending faction, not selling 'our country and consciences', landlord mercy, and honest shopkeeping (para 29).
- **核心问题**：Surface question (asked by the persona): "How this number shall be reared and provided for?" (para 6), i.e. how 120,000 poor children born each year can stop being a burden on the kingdom. Real question (analyst's reconstruction from the irony): what does it say about Ireland's rulers, landlords, consumers and the political-arithmetic way of thinking that a plan to eat children can follow 'logically' from their premises, while the obvious real remedies, many within Ireland's own power, go untried?
- **一句话主旨**：Swift has a 'projector' persona argue, in calm cost-benefit language, that poor Irish infants be sold as food for the rich. Pushing the premises to this monstrous conclusion does three things. It exposes how landlords and England already 'devour' the Irish poor. It shows the moral bankruptcy of treating people as commodities. And through the 'let no man talk to me of other expedients' list (para 29), it condemns Ireland's own ruling class, gentry and consumers for refusing remedies within their own power: taxing absentees, buying native goods, giving up foreign luxury and vanity, ending faction, not selling 'our country and consciences', landlord mercy, and honest dealing.

##### 结构纲要

| 部分 | 要旨 |
|---|---|
| Title and opening tableau (paras 1–3) | Pictures beggar mothers and children. Claims 'all parties' agree the children are a grievance. Widens the scheme to all infants of parents unable to support them. |
| Critique of other projectors and the demographic computation (paras 4–7) | Says rival projectors are 'grossly mistaken in their computation' (4). Adds the advantage of preventing abortions and infanticide (5). Subtracts step by step from 1.5 million souls to 120,000 poor children born each year, who cannot be employed or taught to steal before age six (6). Merchants report that children are no 'saleable commodity' before age twelve (7). |
| The proposal itself (paras 8–16) | The 'humble' proposal is announced (8). An 'American acquaintance' vouches for a one-year-old as wholesome food (9). 20,000 are reserved for breeding and 100,000 sold to 'persons of quality' (10). Weights (11). Landlords have 'the best title' (12). Seasonality and Papist reduction (13). Prices: 2s nursing, 10s carcass, 8s 'neat profit' (14). Gloves and boots from the skin (15). Shambles in Dublin (16). |
| Refinement rejected and digressions (paras 17–19) | The persona turns down a friend's idea of eating 12–14-year-olds, partly because some might call it 'cruelty' (17). The Psalmanazar anecdote, with a jab at extravagant, penniless town girls (18). The aged and the young labourers are already 'happily' dying off (19). |
| Six numbered advantages and the consumption estimate (paras 20–28) | Return to subject (20). Fewer Papists (21). Something tenants can surrender for rent (22). £50,000 a year added to the nation's stock, with money circulating at home (23). Breeders' profit (24). Tavern trade (25). Marriage, maternal tenderness and husbands' restraint (26). Further uses such as barrelled beef (27). Dublin takes 20,000 carcasses, the rest of the kingdom 80,000 (28). |
| The 'other expedients' passage and the persona's turn (paras 29–31) | The only admitted objection, depopulation, is embraced as intended. The scheme is said to be for Ireland alone. Under 'let no man talk to me of' come the real reforms: taxing absentees, native manufactures, rejecting foreign luxury, curing women's vanity and gaming, parsimony, patriotism, ending faction, not selling 'our country and consciences', landlord mercy, honest shopkeepers (29). These are refused until there is 'some glympse of hope' they will be tried (30). The persona says he fell on this scheme after despairing of 'visionary' proposals, and notes it risks no offence to England, a country that would 'eat up our whole nation' (31). |
| Challenge to critics and declaration of disinterest (paras 32–33) | The persona will accept an equally 'innocent, cheap, easy, and effectual' offer. He challenges critics to feed 100,000 'useless mouths', and to 'ask the parents' whether they would not rather have been sold at age one, supplying the answer himself (32). He ends by claiming no personal interest, since his youngest child is nine and his wife past child-bearing (33). |

##### 关键术语

- projector / scheme
- computation (political arithmetic)
- breeders
- saleable commodity
- publick good
- landlords 'devour'
- Papists / the Pretender
- nation's stock
- other expedients
- useless mouths
- persons of quality
- disinterest (no personal interest)

##### 五阶画像


###### o1

- **原文在场判定**：显性
- **得分**：0.75
- **理由**：The text sets up a proposition and argues for it with figures, subtraction steps (para 6), prices (para 14), weights (para 11), reports from 'authorities' (paras 7, 9, 13) and a numbered list of advantages (paras 21–26). This parodies policy demonstration, but the proof-like structure is plainly on the page. Its soundness is undermined on purpose, because the premise that people are commodities is the target. So order 1 is enacted in order to be exposed. The score measures how far the text performs proof, not how sound the proof is.

###### 原文短引

- grossly mistaken in their computation
- about two hundred thousand couple, whose wives are breeders
- hundred and twenty thousand children of poor parents
- encreased fifty thousand pounds per annum

###### o2

- **原文在场判定**：隐性
- **得分**：0.40
- **理由**：The text never models a dynamic system outright, but it supplies material for rebuilding one. First, the scheme's predicted incentive effects: mothers' care, husbands' treatment of pregnant wives, landlord popularity, money circulating at home (paras 14, 23, 26). Second, and more important, a self-reproducing loop of misery: landlord oppression leads to the impossibility of paying rent, then to want, and the misery is passed on to the next generation 'for ever' (para 32). Both are stated as one-way consequences rather than analysed as feedback, so this order is implicit. Any loop structure is analyst reconstruction.

###### 原文短引

- Thus the squire will learn to be a good landlord
- It would encrease the care and tenderness of mothers
- the money will circulate among our selves
- intailing the like, or greater miseries

###### o3

- **原文在场判定**：隐性
- **得分**：0.25
- **理由**：There is only a thin, ironic trace of strategy revision. The persona says he moved from 'vain, idle, visionary' proposals to this one after years of failure (para 31). He states a criterion for revising his view ('equally innocent, cheap, easy, and effectual', para 32) and a condition for reconsidering the real reforms ('glympse of hope', para 30). The text never discusses updating models from data or error. The arc parodies learning from policy failure and non-implementation, so it is implicit at best.

###### 原文短引

- wearied out for many years with offering vain, idle, visionary thoughts
- I am not so violently bent upon my own opinion
- till he hath at least some glympse of hope

###### o4

- **原文在场判定**：显性
- **得分**：0.75
- **理由**：The text's main work is an audit of its own frame, carried out through irony rather than stated head-on. It turns against four things. The goal itself: people valued by usefulness to the 'publick'. Who defines the problem: 'agreed by all parties' (para 2), 'persons of quality', 'politicians'. The complicity of rulers and observers: landlords who 'devoured' the parents (para 12), England, which would 'eat up our whole nation' (para 31), and, in para 29, Ireland's own gentry, women, factions and shopkeepers, who 'sell our country and consciences for nothing'. The speaker's claimed neutrality: the closing disinterest clause (para 33). The 'other expedients' list (para 29) openly names the frame the persona refuses to discuss. The closing appeal to 'ask the parents of these mortals' (para 32) invokes the victims' standpoint, but the persona supplies their presupposed answer; the poor never speak. Caveat: the reflexivity is staged through a persona and depends on the reader seeing the irony.

###### 原文短引

- who, as they have already devoured most of the parents
- not to sell our country and consciences for nothing
- Of teaching landlords to have at least one degree of mercy
- which would be glad to eat up our whole nation
- first ask the parents of these mortals
- I have not the least personal interest

##### 主导阶次

- 4
- 1

- **阶次结构判定**：Order 4 is explicit and dominant, carried out through satirical irony, including the self-indictment of Ireland's ruling and consuming classes in para 29. Order 1 is explicit as a deliberately staged, self-undermining mock proof. Order 2 is implicit (incentive effects; poverty reproducing across generations). Order 3 is only faintly implicit (the persona's ironic 'learning' from failed reforms).

##### 分析计划

| 阶次 | 聚焦 |
|---|---|
| 1 | Rebuild the persona's argument chain. Premises: children as 'saleable commodity' (para 7), the nation's good as 'stock' (para 23). The demographic subtraction 1.5M → 200k couples → 170k → 120k (para 6). Cost and price figures: 2s nursing, 10s carcass, 8s 'neat profit' (para 14). The six numbered advantages (paras 21–26). Test internal validity against soundness, and locate where valid-looking reasoning rests on a monstrous premise. That is the satirical point: rigour cut loose from moral premises. |
| 2 | Rebuild from the text: (a) the scheme's predicted incentive effects, namely maternal tenderness, marriage, husbands' restraint, landlord popularity and money circulating at home (paras 14, 23, 26); (b) the generative loop the text points to, in which landlord oppression and the 'impossibility of paying rent without money or trade' lead to want and to misery 'intailed' on the next generation (para 32), together with the domestic drains listed in para 29 (absentees, foreign luxury, cheating shopkeepers); (c) landlords and England 'devouring' as an extractive mechanism (paras 12, 31). Label all loop structure as analyst reconstruction. |
| 3 | Limit this to the ironic learning arc: the persona's move from 'visionary' reforms to the scheme after 'utterly despairing' (para 31), the stated criterion for accepting a rival offer (para 32), and the 'glympse of hope' condition (para 30). Read it as a parody of policy updating driven by failure and non-implementation. Do not project data- or model-updating machinery onto the text. |
| 4 | Main focus. Examine: the persona as a framing device and the gap between speaker and author; the 'publick good' and cost-benefit framing as the real target; who defines the problem ('all parties', 'persons of quality', 'politicians'); the complicity of foreign and domestic rulers (para 12 'devoured', para 31 England); the self-indictment of the Irish gentry, women, factions and shopkeepers in the 'other expedients' list (para 29) as the suppressed real agenda; the invocation of the victims' standpoint in para 32, where the persona answers for the poor and they never speak; and the ironic disinterest clause (para 33). Also examine the text's own blind spots, such as the sectarian anti-Papist (paras 13, 21) and misogynist (paras 18, 29) asides, which may belong to the persona, to Swift, or to both. |

- **分类置信度**：0.85
- **分类说明**：This is a mixed genre. The surface form is a practical policy pamphlet (a 'projector' proposal), but the real kind is satirical imaginative literature with a political-critical purpose. Read at face value as policy, it would be misclassified entirely. Rating order 4 as explicit depends on irony. The text never steps out of the persona to state the critique directly, except in the 'other expedients' passage (para 29) and in sharp lines such as 'devoured most of the parents' (para 12). A reader who missed the irony would see only order 1. The order 1 score measures how far the text performs proof, not how sound its argument is. Some passages (anti-Catholic, misogynist) cannot be cleanly assigned to the persona or to Swift. The para 29 self-indictment blends genuine reform demands with the persona's contempt, and the two are hard to separate. The genre weights between 文学 and 评论/观点 are a judgement call. Paragraph numbering: para 1 = 'It is a melancholy object', 33 paragraphs in total, title block excluded.

##### 原文证据

| 引文 | 位置 | 支撑 |
|---|---|---|
| How this number shall be reared and provided for? | para 6 | Surface central question posed by the persona |
| I have always found them grossly mistaken in their computation | para 4 | Political-arithmetic genre being parodied; order-1 performance |
| a boy or a girl, before twelve years old, is no saleable commodity | para 7 | Commodity premise, the hidden target of the mock proof |
| who, as they have already devoured most of the parents, seem to have the best title to the children | para 12 | Irony breaking through: landlord complicity (order 4) |
| the nation’s stock will be thereby encreased fifty thousand pounds per annum | para 23 (Thirdly) | Cost-benefit framing of the 'publick good' (order 1 and order 4 target) |
| Of curing the expensiveness of pride, vanity, idleness, and gaming in our women | para 29 | Self-indictment of Irish consumers; also a misogynist blind spot |
| Of being a little cautious not to sell our country and consciences for nothing | para 29 | Self-indictment of the Irish ruling class, added to thesis and subject_domain |
| Of teaching landlords to have at least one degree of mercy towards their tenants | para 29 | Real reform agenda hidden under 'let no man talk to me of' |
| I could name a country, which would be glad to eat up our whole nation without it | para 31 | English domination as devourer (order 4; order-2 extraction image) |
| first ask the parents of these mortals, whether they would not at this day think it a great happiness | para 32 | Victims' standpoint invoked, but the persona presupposes their answer |
| intailing the like, or greater miseries, upon their breed for ever | para 32 | Material for the implicit order-2 intergenerational loop |
| having been wearied out for many years with offering vain, idle, visionary thoughts | para 31 | Thin ironic order-3 'learning from failure' arc |
| I have not the least personal interest in endeavouring to promote this necessary work | para 33 | Ironic disinterest clause; reflexive check on the speaker's neutrality |

- **修订说明**：Changes made in response to the order-4 directive (minor). (1) subject_domain and thesis now include the self-indictment of Ireland's own ruling and consuming classes in para 29: absentees, foreign luxury, women's vanity, faction, 'sell our country and consciences', landlord mercy, cheating shopkeepers. This aligns order 0 with the corrected order-1 thesis, so the text does not appear to blame only England and landlords. (2) In o4.rationale, 'moves the right to judge onto the victims' is replaced by 'invokes the victims' standpoint, but the persona supplies their presupposed answer; the poor never speak'. The order_structure and the order-4 analysis_plan were adjusted to match. (3) structure_outline is re-indexed with para 1 = 'It is a melancholy object' (33 paragraphs). The old ranges were off by about two: the proposal is now 8–16, digressions 17–19, advantages 20–28, the other-expedients passage and the persona's turn 29–31, the challenge and disinterest clause 32–33. Paragraph numbers were added throughout rationales and plans, and an evidence array with locations on the same index was supplied. (4) Housekeeping: order_profile quotes were trimmed to the 60-character limit, without changing their substance. Unchanged: genres and weights, adler_kind, the presence and scores for all orders, dominant orders [4,1], and the overall caveats, apart from added notes on para 29 and on the paragraph index.


_本阶共 2 个版本，以上为最终版。_


## 一阶 · 证明理性

> 固定：定义、公理与推理规则　｜　开放：结论（可推导、可检验）
>
> 文本主张了什么？论证是否有效、前提是否可靠？如何检验？


> **原文在场判定：● 显性**　The persona builds an explicit proof-like structure in the text. It states a problem (para 6), works through a step-by-step demographic subtraction (para 6), cites market testimony (para 7), and announces a formal proposal (paras 8–10). It gives weights and prices (paras 11, 14), appeals to authorities (para 6 the Cavan gentleman, para 7 merchants, para 9 'a very knowing American', para 13 'a grave author', para 18 Psalmanaazor), lists six numbered advantages (paras 21–26), estimates consumption (para 28), and dismisses objections and rival 'expedients' (paras 29–30). It closes by challenging critics (para 32). A second argument sits on top of the first: the work's implied reductio ad absurdum against the premises. It is anchored in lines such as 'devoured most of the parents' (para 12), 'eat up our whole nation' (para 31) and the 'other expedients' list (para 29). Both layers can be located in the text. The persona's chain is performed openly, and the counter-argument is carried by irony.
>
> - “grossly mistaken in their computation”
> - “about two hundred thousand couple, whose wives are breeders”
> - “hundred and twenty thousand children of poor parents”
> - “How this number shall be reared and provided for?”
> - “stock will be thereby encreased fifty thousand pounds”

- **本阶结论**：At order 1 the text runs two arguments. The persona's case for selling 100,000 one-year-olds as food is a staged proof. It uses exact subtraction, pricing, appeals to authority, six numbered advantages and dismissal of objections. Its arithmetic checks out. But it rests on an unstated and indefensible premise (P14: a child's value equals its market yield) and on anonymous hearsay, and it refutes itself twice: the scheme 'prevents infanticide' by killing infants, and it aims at depopulation while keeping a breeding stock. The work's implied argument (P15) is a reductio with a two-part indictment. Part (a) is that landlords and England already 'devour' the Irish poor (paras 12, 31, 32). Part (b) is that the Irish political nation and readership are complicit through foreign luxury, women's 'pride, vanity, idleness, and gaming', faction, selling 'country and consciences', dishonest shopkeepers (para 29) and extravagant 'plump young girls' (para 18). The satire works by pairing high validity with near-zero soundness in the persona's chain. Under equal scrutiny, though, the descriptive premises of the work's own counter-argument are asserted through metaphor and accusation rather than shown.

##### 文本在本阶的运作强度

- **得分**：0.75
- **说明**：The text performs order-1 apparatus openly and in detail: computation, figures, authorities, numbered advantages and rebuttal of objections. The score is not higher because the proof is staged in order to be refuted. The text uses order 1 as a tool for its order-4 critique rather than as a sincere demonstration. This matches the explicit presence rating and the order-0 score of 0.75.

##### 原文证据

| 引文 | 位置 | 支撑 |
|---|---|---|
| I have always found them grossly mistaken in their computation | para 4 | The persona sets arithmetic accuracy as his standard of a good proposal. |
| I calculate there may be about two hundred thousand couple, whose wives are breeders | para 6 | Base figure of the demographic subtraction (A1); the livestock term 'breeders'. |
| There only remain a hundred and twenty thousand children of poor parents annually born | para 6 | Conclusion of the subtraction 200k→170k→120k (P2). |
| a boy or a girl, before twelve years old, is no saleable commodity | para 7 | Commodity premise (P3, P14); merchants' testimony as authority (A2). |
| a young healthy child well nursed, is, at a year old, a most delicious nourishing | para 9 | P5, which rests on hearsay from 'a very knowing American'. |
| twenty thousand may be reserved for breed, whereof only one fourth part to be males | para 10 | Main thesis P6; the breeding stock conflicts with the depopulation aim (A8). |
| the fore or hind quarter will make a reasonable dish | para 10 | Quarter-per-dish logic, which makes the 'four dishes' of para 14 consistent. |
| landlords, who, as they have already devoured most of the parents | para 12 | Part (a) of the implied indictment (P15, A10). |
| the mother will have eight shillings neat profit | para 14 | Profit computation A4 (10s − 2s). |
| a little bordering upon cruelty, which, I confess, hath always been with me the strongest objection | para 17 | Cruelty is applied as an objection selectively (A8, illogical). |
| appear at a playhouse and assemblies in foreign fineries which they never will pay for | para 18 | Part (b) of the implied indictment: blame on extravagant, penniless town girls (gendered). |
| the nation's stock will be thereby encreased fifty thousand pounds per annum | para 23 (Thirdly) | A5: avoided cost booked as added wealth. |
| Men would become as fond of their wives... as they are now of their mares in foal | para 26 (Sixthly) | Livestock analogy in A6. |
| Of curing the expensiveness of pride, vanity, idleness, and gaming in our women | para 29 | Part (b): gendered blame within the 'other expedients' list. |
| Of being a little cautious not to sell our country and consciences for nothing | para 29 | Part (b): complicity of the Irish political nation. |
| till he hath at least some glympse of hope, that there will ever be some hearty and sincere attempt | para 30 | The remedies are dismissed as unattempted, not as ineffective (A2 vs P11). |
| I could name a country, which would be glad to eat up our whole nation without it | para 31 | Part (a): England as devourer (P15). |
| by the oppression of landlords, the impossibility of paying rent without money or trade | para 32 | Part (a): landlord oppression as the cause of the parents' misery (A10). |
| I have no children, by which I can propose to get a single penny | para 33 | Disinterest clause (P13, A11). |

##### 缺口与盲区

- Part (a) of the work's implied argument (P15) gives no figures for the extraction it blames, such as rents, absentee remittances or English trade restrictions. Its descriptive premises rest on metaphor ('devoured', 'eat up').
- Part (b) of P15 (women's vanity and gaming, faction, cheating shopkeepers, extravagant town girls) is asserted as accusation with no supporting instance or measure. Its gendered and class-specific direction of blame is not examined at order 1 within the text.
- The text never openly marks which premises belong to the author and which to the persona. Order 1 alone cannot settle whether the anti-Papist (paras 13, 21) and misogynist (paras 18, 29) claims are part of the refuted premise set or are shared by the author.
- The persona's base data (1.5 million souls; 200,000 couples; the 3:1 Papist ratio) has no source anywhere in the text.
- The real remedies in para 29 are listed but not argued for. The text shows only that they have not been tried, not that they would work.

- **修订说明**：Revised under the order-4 directives and the updated order 0. (1) Major: P15 now states a two-part indictment. Part (a) is landlords and England devouring the poor (paras 12, 31, 32). Part (b) is the complicity of the Irish political nation and readership: foreign luxury, women's 'pride, vanity, idleness, and gaming', 'animosities and factions', selling 'country and consciences for nothing', cheating shopkeepers (para 29), and the 'plump young girls' in 'foreign fineries' (para 18). Part (b) is added to A10's premises. P11, the 'other expedients' term and A9's assessment now cover the full para 29 list. The verdict notes that part (b) shifts blame in gendered and class-specific ways, which order 4 identifies as unaudited. The P15 test now covers both parts. (2) Minor: the 'two dishes ... four dishes' slippage is deleted from adler_critiques.illogical and from A4's assessment, because para 10's quarter-per-dish logic makes 'four dishes' (para 14) consistent. The Psalmanazar-impostor point is moved from adler_critiques.uninformed to analyst_extensions; uninformed now notes only the text-internal second-hand status of that report. A10's soundness is lowered from 0.75 to 0.55 and explicitly made conditional on external evidence of extraction. An incomplete-critique item was added on the unevidenced part (b) accusations, to correct the asymmetric scrutiny. (3) Alignment with the revised order 0: all locations now use the para 1–33 index (para 1 = 'It is a melancholy object'), and an evidence array with paragraph locations is supplied. Presence quotes were trimmed to the 60-character limit; the over-long quotes in the previous version are fixed. Unchanged: presence level, text_engagement 0.75, terms P1–P14, A1–A3 and A5–A8, A11, and the other tests and critiques, which were not challenged and still hold.

##### 关键词义

| 术语 | 定义/用法 | 歧义 |
|---|---|---|
| computation | The persona's method: counting and pricing people in the manner of political arithmetic. He faults rival projectors as 'grossly mistaken in their computation' (para 4), so arithmetic accuracy is his stated standard of a good proposal. | The word slides between arithmetic correctness, which the persona largely meets, and soundness of judgement, which he fails completely. The satire runs on this gap. |
| breeders | Wives of poor couples who can bear children ('two hundred thousand couple, whose wives are breeders', para 6). It later covers the 20,000 'reserved for breed' (para 10) and the 'constant breeders' who earn 8s a year (para 24). | It is a livestock word applied to people. The key premise that people are stock is built into the vocabulary rather than argued for. |
| saleable commodity | Something with a market price 'on the exchange'. A child under 12 is 'no saleable commodity' and at 12 fetches at most £3 2s 6d (para 7). | It quietly turns 'value of a child' into 'market price of a child'. Every later cost-benefit step depends on this equivalence. |
| publick / publick good | The goal the scheme claims to serve: 'making them beneficial to the publick' (title). The closing motive is 'the publick good of my country, by advancing our trade, providing for infants, relieving the poor, and giving some pleasure to the rich' (para 33). | The 'publick' is assumed to exclude the infants themselves. 'Providing for infants' means killing them, so the term contradicts itself inside the argument. |
| nation's stock | National wealth, figured as savings on maintenance: 100,000 children × 10s a year = £50,000 a year (para 23). | It counts an avoided cost as an addition to wealth and leaves out the loss of the people themselves. |
| burden / useless mouths | Children who cost more to maintain than they yield ('the charge of nutriments and rags having been at least four times that value', para 7). Critics are asked how to feed 'a hundred thousand useless mouths and backs' (para 32). | 'Useless' is defined only by market return, which presupposes the evaluative frame the work attacks. |
| objection | Considerations against the scheme. The persona can think of 'no one objection' except depopulation, which he calls a 'principal design' (para 29). Cruelty is named as 'the strongest objection against any project' only when he rejects the friend's refinement (para 17). | Cruelty counts against eating 12–14-year-olds but not against eating 1-year-olds. The standard is applied selectively. |
| other expedients | The reforms listed under 'let no man talk to me of' (para 29): taxing absentees at 5s in the pound; using only Irish goods; rejecting foreign luxury; curing 'pride, vanity, idleness, and gaming in our women'; parsimony and temperance; loving our country; quitting 'animosities and factions'; not selling 'our country and consciences for nothing'; landlord mercy; honest shopkeepers. | The persona sets them aside because they will never be sincerely attempted (para 30), not because they would fail, which recasts 'impossible' as 'not willed'. The list also mixes structural reforms (absentee tax, landlord mercy) with moral accusations aimed at women, factions and traders. |

##### 命题

| 编号 | 表述 | 类型 | 角色 |
|---|---|---|---|
| P1 | (Persona, para 2) The great number of beggar children is, by common agreement, a serious grievance, and whoever finds a 'fair, cheap and easy' way to make them useful deserves a statue. | 规范性 | 前提 |
| P2 | (Persona, para 6) Of 1.5 million people, about 200,000 couples are 'breeders'. Taking away 30,000 who can maintain their children and 50,000 lost to miscarriage or first-year death leaves 120,000 children of poor parents born each year. | 描述性 | 前提 |
| P3 | (Persona, paras 6–7) These children cannot be employed in handicraft or agriculture, cannot live by stealing before about six, and cannot be sold profitably before twelve (at most £3 2s 6d, against nurture costing 'at least four times that value'). | 描述性 | 前提 |
| P4 | (Persona, para 6) Every method proposed so far for rearing them is 'utterly impossible' under present conditions. | 描述性 | 前提 |
| P5 | (Persona, para 9, on the authority of 'a very knowing American') A healthy, well-nursed one-year-old is 'a most delicious nourishing and wholesome food'. | 描述性 | 前提 |
| P6 | (Persona, main thesis, para 10) Of the 120,000, 20,000 should be kept for breeding (one quarter male) and 100,000 sold at one year old as food to 'persons of quality and fortune'. | 规范性 | 主论点 |
| P7 | (Persona, paras 4, 10, 11, 14) The scheme is profitable. Nursing costs about 2s a year and a carcass sells for about 10s, so the mother clears '8s neat profit'. A 12 lb newborn grows to 28 lb in a year and makes two dishes for guests or four quarter-dishes for a family. | 因果性 | 分论点 |
| P8 | (Persona, paras 5, 21–26) The scheme has six numbered advantages: fewer Papists; tenants get something that can be distrained for rent; national stock rises by £50,000 a year; breeders gain 8s and escape maintenance costs; taverns gain custom; marriage, maternal tenderness and husbands' gentleness increase. It also prevents abortion and infanticide. | 因果性 | 分论点 |
| P9 | (Persona, para 28) Dublin would take about 20,000 carcasses a year and the rest of the kingdom 80,000. | 预测性 | 分论点 |
| P10 | (Persona, para 29) The only possible objection is depopulation, and that is 'one principal design' of the scheme. | 规范性 | 分论点 |
| P11 | (Persona, paras 29–30) The other expedients should not be 'talked of' until there is a 'glympse of hope' that they will be sincerely attempted. These are: taxing absentees, using only Irish goods, rejecting foreign luxury, curing women's 'pride, vanity, idleness, and gaming', parsimony, patriotism, quitting factions, not selling 'country and consciences', landlord mercy, honest shopkeepers. | 规范性 | 分论点 |
| P12 | (Persona, para 32) Critics must first show how to feed 100,000 'useless mouths' and must ask poor parents whether they would not rather have been sold for food at a year old. | 规范性 | 分论点 |
| P13 | (Persona, para 33) The author has no personal interest in the scheme: his youngest child is nine and his wife is past child-bearing. | 描述性 | 前提 |
| P14 | (Hidden premise of the persona's chain, drawn from 'saleable commodity' para 7, 'breeders' para 6, 'nation's stock' para 23) A child's value to the public equals its net market or monetary yield, so a policy is justified if it turns negative net yield into positive. | 规范性 | 隐含前提 |
| P15 | (Implied claim of the work, reconstructed from irony) Arithmetic that treats people as stock leads validly to monstrous conclusions, and the real remedies are known but not attempted. The indictment has two parts. (a) Landlords and England already in effect consume the Irish poor ('devoured most of the parents', para 12; 'eat up our whole nation', para 31; 'the oppression of landlords', para 32). (b) The Irish political nation and readership are complicit through 'foreign luxury', women's 'pride, vanity, idleness, and gaming', 'animosities and factions', selling 'our country and consciences for nothing', and shopkeepers who 'cheat and exact' (para 29), and through penniless 'plump young girls' in 'foreign fineries' (para 18). | 规范性 | 主论点 |

##### 论证链

| 编号 | 结论 | 前提 | 推理类型 | 隐含假设 | 所用证据 | 有效性 | 可靠性 | 简评 |
|---|---|---|---|---|---|---|---|---|
| A1 | P2 | 1.5 million souls ('usually reckoned')、about 200,000 breeding couples、subtract 30,000 self-sufficient couples、subtract 50,000 for miscarriage or infant death | 演绎 | Each breeding couple produces exactly one child per year、Losses can be subtracted from couples rather than from births、The 30,000 figure is generous ('I apprehend there cannot be so many') | The persona's own estimates (para 6). No source is given for 1.5 million or for 200,000 couples. | 0.85 | 0.40 | The arithmetic is exact (200k−30k=170k; 170k−50k=120k). The base figures are bare estimates, and the one-birth-per-couple assumption is never stated. It works as a performance of 'correct computation' but is unsupported as demography. |
| A2 | P4 | P3、the 'principal gentleman in the county of Cavan' on child theft (para 6)、merchants on child sale prices (para 7) | 权威 | Market value and employability are the only ways a child can be 'provided for'、Present conditions (no work, no trade) are fixed | Testimony of a Cavan gentleman and 'our merchants': £3 to £3 2s 6d at age 12, against nurture costing 'at least four times that value'. | 0.50 | 0.35 | The move from 'unprofitable under present conditions' to 'utterly impossible by all the methods hitherto proposed' requires present conditions to be unchangeable. The text itself later lists unattempted remedies (P11, paras 29–30) and calls them untried, not ineffective. So 'impossible' turns out to be about political will. |
| A3 | P6 | P2、P4、P5、P14 | 演绎 | Killing and selling infants is an admissible option (never stated, never defended)、The persona's narrow 'publick' does not include the infants | Hearsay from 'a very knowing American of my acquaintance in London' (para 9). | 0.70 | 0.05 | If P14 is granted and moral side-constraints are dropped, the conclusion follows fairly directly: the burden is removed and value is produced. The whole weight rests on P14 and on the unstated admissibility of killing, both false, while P5 rests on anonymous hearsay. This is the satirical core: valid-looking form with collapsed premises. |
| A4 | P7 | Nursing cost about 2s a year, met by begging (para 4)、Sale price about 10s (para 14)、Birth weight 12 lb, 28 lb at one year (para 11)、Two dishes for guests; a quarter makes a family dish, hence four dishes (paras 10, 14) | 演绎 | The 2s cost really falls on the mother (para 4 says she gets it 'by her lawful occupation of begging', which shifts the cost to almsgivers)、Demand among gentlemen exists at 10s | The persona's own reckoning ('I have reckoned upon a medium', para 11). | 0.80 | 0.30 | 10s − 2s = 8s is correct, and the dish counts are consistent (two dishes for an entertainment, four quarter-dishes for family dining). But '8s neat profit' ignores that begging covers the nursing cost, and demand at 10s is simply asserted. |
| A5 | P8 (third advantage: +£50,000 a year) | Maintenance of 100,000 children from age two 'cannot be computed at less than ten shillings a piece per annum' (para 23) | 演绎 | An avoided maintenance cost counts as an addition to national 'stock'、Losing the children's future labour and lives has zero value | Persona's computation (para 23). | 0.75 | 0.15 | The arithmetic is exact (100,000 × 10s = 1,000,000s = £50,000). The accounting category is wrong: avoided spending is booked as wealth created, and the human capital destroyed is left out. A valid calculation inside an unsound frame. |
| A6 | P8 (sixth advantage: marriage, maternal tenderness, husbands' gentleness; also fewer abortions and infanticides) | Children become a source of annual profit instead of expense (para 26)、People care for what is profitable to them, as with 'mares in foal' and 'cows in calf' (para 26) | 类比 | Parental care is driven by monetary incentive、Care for a child destined for slaughter counts as 'tenderness' | Analogy with livestock husbandry. | 0.30 | 0.05 | The livestock analogy works only by assuming the commodification premise again. The claim that the scheme prevents infanticide (para 5) refutes itself, since the scheme is organised infanticide for profit. The text presents the contradiction without comment. |
| A7 | P8 (first advantage: fewer Papists) | A fish diet increases fertility, so more births nine months after Lent (from 'an eminent French physician', para 13)、Popish infants outnumber others 'at least three to one' (para 13)、More Catholic infants will be slaughtered | 权威 | Reducing Catholics is a public good、The 'grave author's' fertility claim is reliable | An unnamed 'grave author'; the 3:1 ratio is asserted (paras 13, 21). | 0.55 | 0.10 | If the ratio held and the scheme were applied evenly, the Catholic share would fall, so the argument is roughly valid. The authority is unnamed and the value premise is sectarian, offered as a selling point. |
| A8 | P10 | Depopulation is the only conceivable objection、Depopulation is intended (para 29) | 演绎 | Cruelty is not an objection to eating one-year-olds, though it is 'the strongest objection against any project' when the 12–14-year-old refinement is rejected (para 17) | None beyond assertion. | 0.40 | 0.05 | It disposes of the objection by redescribing it as a goal. This conflicts with keeping 20,000 for breeding (para 10), with rejecting the refinement because females 'would become breeders' and their loss would be 'a loss to the publick' (para 17), and with the sixth advantage of encouraging marriage and reproduction (para 26). |
| A9 | P11 (and by implication P15) | The listed expedients have never met with a 'hearty and sincere attempt' (para 30)、Proposing what will not be attempted is 'vain, idle, visionary' (para 31) | 归纳 | Past failure to implement predicts future failure | The persona being 'wearied out' and 'utterly despairing of success' (para 31); shopkeepers who 'could never yet be brought to make one fair proposal of just dealing' (para 29). | 0.50 | 0.50 | As the persona's argument it moves from 'not attempted' to 'not worth discussing'. As the work's implied argument it turns around: the text names the real remedies and lays the blame on will. That blame falls not only on landlords (mercy) and absentees (tax) but also on Irish consumers, women, factions and shopkeepers. This is where the reductio is most openly marked, and where its targets widen beyond England and landlords. |
| A10 | P15 | A3–A8: valid-looking derivations from P14 yield a monstrous conclusion、(a) 'landlords, who, as they have already devoured most of the parents' (para 12)、(a) 'I could name a country, which would be glad to eat up our whole nation without it' (para 31)、(a) the parents' misery 'by the oppression of landlords, the impossibility of paying rent without money or trade' (para 32)、(b) para 29: 'foreign luxury'; 'pride, vanity, idleness, and gaming in our women'; 'animosities and factions'; 'sell our country and consciences for nothing'; shopkeepers who 'cheat and exact upon us'、(b) para 18: 'plump young girls' who 'appear ... in foreign fineries which they never will pay for'、P11: the list of known but unattempted remedies (paras 29–30) | 演绎 | The reader rejects the conclusion (eating children) as absurd、Rejecting the conclusion forces, by modus tollens, rejection of the commodifying premises and the existing practice they mirror、The persona is not the author, at least where the reductio is concerned、The part (b) accusations are the author's sincere charges rather than persona colouring (not settled by the text) | The persona's own chain, plus the ironic asides naming landlords and England (part a) and the moral accusations against the Irish gentry, consumers, women, factions and traders (part b). | 0.80 | 0.55 | As a reductio the structure is strong: valid inference from shared premises (people as stock, national good as aggregate money) yields an unacceptable result, so the premises must go. Soundness is lowered and explicitly conditional. Part (a)'s factual load is carried by metaphor ('devoured', 'eat up') with no figures. Part (b)'s charges (women's vanity and gaming, cheating shopkeepers, extravagant girls) are bare accusations with no instance or measure. Both depend on external evidence of extraction and of domestic waste, and on the reader seeing the irony. Applying the scrutiny used on the persona's figures, the work's descriptive premises are no better documented. |
| A11 | P13 (and the credibility of P6) | No young children、Wife past child-bearing (para 33) | 演绎 | Disinterest guarantees good judgement | Self-report. | 0.30 | 0.50 | Lack of personal gain does not make a proposal sound. Being exempt is exactly what lets the speaker propose the scheme for others, so the clause shows his distance from the cost rather than his impartiality. |

##### Adler 四种批评


###### 知识不足

- The persona's chain never considers any value of a child other than market or maintenance value (P14). This is a strategic gap inside the persona's argument, and the work exposes it.
- The demographic base (1.5 million souls, 200,000 breeding couples) has no source ('usually reckoned', 'I calculate', para 6). Fertility and mortality are not modelled, and one birth per couple per year is assumed.
- The chain of authority is weak even by the text's own account. The 'very knowing American' (para 9) and the 'grave author' (para 13) are unnamed. The Formosan precedent reaches the persona only at second hand, through a friend who heard it 'in conversation' from Psalmanaazor (para 18).

###### 知识错误

- 'A most delicious nourishing and wholesome food' (P5, para 9) rests only on hearsay from an anonymous American. As a factual premise it has no support.
- The third advantage (para 23) counts avoided maintenance spending as an increase in 'the nation's stock'. That is an accounting error, because the destroyed future labour is not netted out.
- '8s neat profit' (para 14) ignores para 4's statement that the 2s nursing cost is met by begging, so the cost is shifted to almsgivers rather than removed.

###### 不合逻辑

- Self-refutation: the scheme is said to 'prevent those voluntary abortions, and that horrid practice of women murdering their bastard children' (para 5), yet it consists of killing infants for money.
- Inconsistent aims: depopulation is 'one principal design' (para 29), yet 20,000 are kept for breed (para 10), the refinement is rejected because females 'would become breeders' and their loss would be 'a loss to the publick' (para 17), and the sixth advantage promotes marriage and reproduction (para 26).
- Selective standard: cruelty is 'the strongest objection against any project' for adolescents (para 17) but is never applied to one-year-olds.
- Equivocation on 'providing for infants' (para 33) and 'a settlement for life to the poor babes' (para 26), where to provide means to slaughter.
- A2's slide from 'unprofitable under present conditions' to 'utterly impossible by all the methods' (para 6) is contradicted by paras 29–30, which concede that the alternatives are unattempted rather than unworkable.
- A11: disinterest (para 33) is offered as if it supported the merit of the proposal, which is a non sequitur.

###### 分析不完整

- The persona never tests the demand side. Willingness to pay 10s (para 14) and 'one thousand families' as constant customers (para 28) are simply asserted.
- Enforcement and consent are never addressed: how mothers would be brought to sell, and what the legal standing of the 'shambles' would be (para 16).
- The 12-year horizon (para 7, 'at least four times' £3) is not reconciled with the 10s-a-year rate from age two (para 23). Both are lower bounds, so there is no strict contradiction, but the figures are never put together.
- At the level of the work, part (a) of P15 states landlord and English extraction through metaphor ('devoured', para 12; 'eat up', para 31) with no figures for rents, absentee remittances or trade restrictions comparable to those lavished on the mock scheme.
- At the level of the work, part (b) of P15 charges women with 'pride, vanity, idleness, and gaming', town girls with unpaid 'foreign fineries', and shopkeepers with cheating (paras 18, 29) without any instance, measure or causal link to the poverty at issue. The work's own accusations are not held to the standard of evidence by which it mocks the persona's figures.

##### 检验设计

| 对象 | 方法 | 证伪条件 |
|---|---|---|
| P2 | Formal recomputation plus comparison with contemporary population and fertility estimates (e.g. hearth-money-based estimates of Ireland's population around 1730, crude birth rates). Check the arithmetic, the one-birth-per-couple assumption, and whether 50,000 losses out of 170,000 is plausible. | If contemporary estimates put annual births to poor families far from 120,000 (say below 60,000 or above 200,000), or if the mixing of couples and births changes the order of magnitude, P2 fails as a factual premise. |
| A5 / P8 (third advantage) | Formal derivation in the persona's units (20s = £1), then net accounting: subtract the present value of the slaughtered children's future labour and output from the £50,000 avoided cost. | The arithmetic is confirmed (£50,000). The 'stock increase' claim fails if the net figure is negative once lost output is counted, which follows as soon as an adult worker yields more than 10s a year in net value. |
| P10 / A8 (internal consistency of aims) | Consistency check: write the stated aims as constraints. C1 reduce population (para 29); C2 keep a breeding stock (para 10); C3 avoid the 'loss to the publick' of future breeders (para 17); C4 encourage marriage and fertility (para 26). Test whether all can hold at once. | If C1 can be read compatibly with C2–C4 (e.g. reducing only surviving poor children while keeping births up), the incoherence charge weakens. If no reading satisfies all four, the persona's argument is internally inconsistent. |
| P4 vs P11 | Textual and historical check. Does the text claim the 'other expedients' would fail, or only that they will not be attempted (para 30)? Then use external sources to find whether measures such as an absentee tax or Irish-goods-only resolutions were proposed or enacted in Ireland before 1729. | If the text or the record showed these expedients had been seriously tried and had failed, P4's 'utterly impossible' would be defensible and P15's charge of non-implementation would weaken. |
| P15 (the work's implied two-part reductio) | (1) Comparative reading: remove the ironic markers (paras 12, 18, 29, 31, 32) and see whether the remainder still reads as a reductio; add reception evidence. (2) Factual check of part (a) against external data on absentee remittances, rents and English trade restrictions. (3) Factual check of part (b) against evidence on the scale of Irish imports of foreign luxuries and on factional or commercial practice relative to national income. | The reductio reading loses textual footing if competent readers routinely took the proposal at face value despite the markers. Part (a) loses soundness if extraction was negligible relative to Irish output. Part (b) collapses as a causal charge if domestic luxury and dishonest dealing were minor next to structural extraction, which would mean the blame it shifts onto women, consumers and traders is not borne out. |

- **总体判断**：What holds: the persona's arithmetic is internally exact (200k→170k→120k; 120k = 20k + 100k; 10s − 2s = 8s; 100,000 × 10s = £50,000; 20k + 80k = 100k), and the dish counts are consistent (two dishes for guests, four quarter-dishes for a family). That the calculations check out is itself the mechanism of the satire. The work's implied reductio (P15/A10) is structurally strong: valid-looking derivations from commodifying premises reach an unacceptable conclusion, which forces those premises to be rejected. The 'other expedients' passage (paras 29–30) confirms the reductio by recasting 'impossible' as 'never sincerely attempted'. What is doubtful: every factual premise of the persona rests on bare assertion or on authorities the text leaves unnamed or second-hand. These include P2's base figures, P5's 'wholesome food', the 10s demand, the 3:1 Papist ratio and the fish-fertility claim. P14 is false and never defended. The aims are mutually inconsistent, and the claim to prevent infanticide refutes itself. On whom the reductio targets: the indictment has two parts. Part (a) charges landlords and England with devouring the poor (paras 12, 31, 32). Part (b) charges the Irish political nation and readership with complicity through foreign luxury, faction, selling 'country and consciences', cheating shopkeepers, women's 'pride, vanity, idleness, and gaming' (para 29) and penniless girls in 'foreign fineries' (para 18). Part (b) shifts part of the blame in gendered and class-specific ways, onto women and consumers as well as traders, and the text does not examine that shift. Order 4 identifies it as unaudited. What should be held open: P15 is sound only conditionally (0.55). Part (a) rests on metaphor and part (b) on unevidenced accusation, so its descriptive soundness depends on external evidence. Whether the sectarian (paras 13, 21) and misogynist (paras 18, 29) material belongs to the refuted premise set or to Swift's own charges cannot be settled at order 1.


### 分析者延伸（非原文内容，与上文严格分开）

| 要点 | 判定依据 |
|---|---|
| Formal reconstruction of the satire as modus tollens. (1) If people are valued only by net market yield (P14) and the public good is aggregate monetary gain, then selling infants as food is justified. (2) Selling infants as food is not justified. (3) Therefore P14 or the aggregate-money conception of the public good is false. The persona supplies (1) at length, the reader supplies (2), and the text never states (3). | Analyst reconstruction from A3–A8 together with the ironic markers in paras 12, 29, 31–33. |
| The 12-year horizon (para 7: nurture costs 'at least four times' £3, so at least about £12) and the maintenance rate (para 23: at least 10s a year from age two, so at least about £5 to age 12) are both lower bounds. Any annual rate of at least about £1.1 satisfies both, which suggests the two figures were not written to be reconciled. | Analyst arithmetic on figures in paras 7 and 23. |
| Psalmanazar, the 'native of the island Formosa' cited in para 18, was widely regarded as an impostor by 1729. If so, the authority behind the Formosan precedent is itself a joke. The text does not say this. Inside the text the claim reaches the persona only at second hand, through the friend. | External historical knowledge. Moved here from adler_critiques.uninformed in this revision. |
| The 'grave author, an eminent French physician' (para 13) is commonly identified as Rabelais, a comic writer. That would make the fish-fertility authority a joke too. The text does not name him. | External knowledge (commonly noted in scholarship). |
| Swift's earlier pamphlets, such as the 1720 Proposal for the Universal Use of Irish Manufacture, argued for several of the para 29 expedients. This supports reading P11 as the author's sincere agenda, but the evidence lies outside this text. | External knowledge; relevant to the test on P4 vs P11. |
| Only external evidence of extraction could raise P15(a) above moderate soundness: absentee rent remittances, English restrictions on Irish trade, rent levels relative to tenant income. P15(b) would need evidence that Irish consumption of foreign luxury and factional conduct materially worsened poverty. Until such evidence is supplied, A10's soundness score is conditional. | Analyst design for equal scrutiny, prompted by the order-4 audit. |


_本阶共 2 个版本，以上为最终版。_


## 二阶 · 生成理性

> 固定：状态变量与作用规则　｜　开放：历史与结果（开放）
>
> 现象是由哪些状态与规则、经由怎样的反馈回路“运行”出来的？


> **原文在场判定：◐ 隐性**　The text never builds or discusses a dynamic model. It does state several causal chains outright, and these can be assembled into stocks, flows and a few loops. All locations use the 33-paragraph index (para 1 = 'It is a melancholy object'). (1) Para 32 gives an intergenerational chain: oppression of landlords → impossibility of paying rent without money or trade → want → like or greater miseries 'intailed' upon the 'breed for ever'. (2) Para 19 gives a work–nourishment–strength trap. (3) Para 1 shows mothers begging instead of working, and children who turn thieves or emigrate 'for want of work'. (4) The Second advantage (para 22) says tenants' corn and cattle are 'already seized'. The child becomes a new asset 'liable to a distress' for rent. (5) Paras 10, 13, 24, 26 and 28 give the persona's market and incentive predictions: a breeding reserve, a 'glutted' market after Lent, the 'inducement to marriage', the 'fattest child' emulation, and cheaper sales outside Dublin. (6) Para 29 gives a policy-resistance mechanism: shopkeepers would collude to gouge if Ireland resolved to buy only native goods. (7) Para 21 links tithes paid 'to an episcopal curate' to Protestant emigration and to the Papist majority. (8) Para 23 contrasts money circulating at home with goods not of 'our own growth and manufacture'. Read with para 29's 'foreign luxury' item, this implies a domestic money drain. (9) Paras 30–31 give the proposer's despair, which follows from implementers' lack of 'hearty and sincere attempt'. Each of these is a one-directional causal statement. The text never closes a loop, analyses delays, or lets the persona's separate effects interact. Every loop below is closed by the analyst from parts the text locates.
>
> - “the impossibility of paying rent without money or trade”
> - “intailing the like, or greater miseries, upon their breed”
> - “cannot get work, and consequently pine away”
> - “their corn and cattle being already seized”
> - “would immediately unite to cheat and exact upon us”


### 因果回路图

```mermaid
flowchart LR
  v0["RentTake"] -->|"-"| v1["TenAssets"]
  v1["TenAssets"] -->|"+"| v0["RentTake"]
  v1["TenAssets"] -->|"-"| v2["Misery"]
  v2["Misery"] -->|"- ⧗"| v1["TenAssets"]
  v3["Money"] -->|"+"| v1["TenAssets"]
  v4["Work"] -->|"+"| v1["TenAssets"]
  v5["ForLux"] -->|"-"| v3["Money"]
  v2["Misery"] -->|"+ ⧗"| v6["HeirMis"]
  v6["HeirMis"] -->|"+ ⧗"| v2["Misery"]
  v7["PoorKids"] -->|"+"| v2["Misery"]
  v7["PoorKids"] -->|"+"| v8["Begging"]
  v8["Begging"] -->|"-"| v4["Work"]
  v4["Work"] -->|"- ⧗"| v9["KidExodus"]
  v4["Work"] -->|"+"| v10["Nourish"]
  v10["Nourish"] -->|"+"| v11["Strength"]
  v11["Strength"] -->|"+"| v4["Work"]
  v2["Misery"] -->|"+"| v12["Deaths"]
  v12["Deaths"] -->|"-"| v13["PoorPop"]
  v13["PoorPop"] -->|"+"| v2["Misery"]
  v14["Tithes"] -->|"+ ⧗"| v15["ProtExit"]
  v15["ProtExit"] -->|"+ ⧗"| v16["PapShare"]
  v17["ChildPrice"] -->|"- ⧗"| v16["PapShare"]
  v17["ChildPrice"] -->|"+"| v1["TenAssets"]
  v17["ChildPrice"] -->|"+"| v3["Money"]
  v17["ChildPrice"] -->|"+"| v18["Care"]
  v18["Care"] -->|"+"| v7["PoorKids"]
  v17["ChildPrice"] -->|"+ ⧗"| v19["Breeding"]
  v19["Breeding"] -->|"+ ⧗"| v7["PoorKids"]
  v7["PoorKids"] -->|"-"| v17["ChildPrice"]
  v20["BuyIrish"] -->|"+"| v21["ShopPrice"]
  v21["ShopPrice"] -->|"-"| v20["BuyIrish"]
  v22["ImplWill"] -->|"- ⧗"| v23["Despair"]
  v23["Despair"] -->|"- ⧗"| v24["Proposal"]
  v22["ImplWill"] -->|"- ⧗"| v0["RentTake"]
```

- **本阶结论**：Order 2 is implicit. The text supplies located causal chains but never models feedback.  Read together, the chains show Irish misery as a product of the system's structure. Reinforcing traps keep it going: work, nourishment and strength (para 19); assets and want (paras 22, 32); and the transmission of the poor condition to each new generation, 'intailing ... upon their breed for ever' (para 32). Balancing loops hold it in place: landlord distraint strips any new asset back to the floor (para 22), and the persona treats death as the clearing mechanism (para 19).  Run on its own stated causal claims, the persona's scheme meets policy resistance. Its income becomes distrainable for rent, its breeding incentives work against the depopulation it calls a 'principal design', and gluts erode its price.  The one real reform the text treats in mechanism terms is a buy-native resolution, and shopkeeper collusion defeats it (para 29). The text treats the will of implementers (landlords, shopkeepers, gentry, rulers) as a given, outside the system. It models only how that missing will produces the proposer's despair (paras 30–31).

##### 文本在本阶的运作强度

- **得分**：0.40
- **说明**：The text states individual causal links clearly and in several places (paras 1, 10, 13, 19, 21–23, 26, 28, 29, 31, 32). It never treats them as interacting dynamics, closes loops, or considers delays. The persona lists effects additively as separate 'advantages'. The material supports rebuilding a model, but most of the generative work is the analyst's. This matches the implicit rating and the order-0 score of 0.4.

##### 原文证据

| 引文 | 位置 | 支撑 |
|---|---|---|
| by the oppression of landlords, the impossibility of paying rent without money or trade | para 32 | R1: the extraction → want chain, and the dependence of TenAssets on Money and Work |
| intailing the like, or greater miseries, upon their breed for ever | para 32 | R1 / L3: misery is transmitted to the next generation as a condition (HeirMis), not as a head-count |
| They cannot get work, and consequently pine away from want of nourishment | para 19 | R2 / L1: the Work → Nourish link |
| they have not strength to perform it | para 19 | R2 / L1: the Strength → Work link that closes the labour trap |
| dying, and rotting, by cold and famine, and filth, and vermin | para 19 | R7 / L5: the persona's death-as-clearing mechanism |
| their corn and cattle being already seized, and money a thing unknown | para 22 | R3 / L4: RentTake depletes TenAssets; the Money stock is near zero |
| which by law may be made liable to a distress | para 22 | R3 / L4: any new tenant asset, the child included, is pulled into rent |
| turn thieves for want of work, or leave their dear native country | para 1 | R4: the Work → KidExodus link |
| instead of being able to work for their honest livelihood | para 1 | R4: the Begging → Work link |
| the markets will be more glutted than usual | para 13 | R6 / L6: supply depresses price |
| where probably they will be sold somewhat cheaper | para 28 | R6: price varies with market conditions |
| This would be a great inducement to marriage | para 26 | R5 / L6: the ChildPrice → Breeding link |
| for fear of a miscarriage | para 26 | R5: the ChildPrice → Care link |
| twenty thousand may be reserved for breed | para 10 | R5: the scheme builds in reproduction, against the depopulation aim |
| Thus the squire will learn to be a good landlord | para 14 | The persona's counter-claim to R3, used to show the persona's effects are never reconciled |
| the money will circulate among our selves, the goods being entirely of our own growth | para 23 | R12: home-produced goods keep money at home, which implies foreign goods drain it |
| Of utterly rejecting the materials and instruments that promote foreign luxury | para 29 | R12: ForLux as a domestic drain named among the expedients |
| would immediately unite to cheat and exact upon us in the price | para 29 | R9 / L7: the BuyIrish → ShopPrice link |
| pay tithes against their conscience to an episcopal curate | para 21 | R8: Tithes → ProtExit; the emigrants are Protestants objecting to episcopal (Established Church) tithes |
| till he hath at least some glympse of hope | para 30 | R10: the proposer's discussion of reform depends on implementers' will |
| wearied out for many years with offering vain, idle, visionary thoughts | para 31 | R10: ImplWill → Despair → Proposal |
| whereby we can incur no danger in disobliging England | para 31 | England appears only as an allusive constraint, so the trade mechanism is moved to analyst_extensions |

##### 缺口与盲区

- The text gives no rates, magnitudes or time constants for the real mechanisms: rent levels, the absentee drain, the scale of foreign-luxury spending, trade restrictions. Delays and loop strengths cannot be estimated from the text.
- The persona's effects are listed additively and never shown interacting. The text never confronts the conflict between breeding incentives (paras 10, 24, 26) and the depopulation aim (para 29). Nor does it reconcile the squire becoming 'a good landlord' (para 14) with the child being distrained for rent (para 22).
- England appears only by allusion ('disobliging England', 'will not bear exportation', 'eat up our whole nation', para 31). The text describes no mechanism by which England constrains Irish trade or work.
- The text treats implementers' will (landlords, shopkeepers, gentry, rulers) as exogenous. It gives no account of what would make them attempt the expedients, and no feedback from the proposer's despair back onto that will.
- The text names domestic drains (foreign luxury, women's 'pride, vanity, idleness, and gaming', faction, para 29) without mechanism or magnitude. Only the money-circulation contrast in para 23 hints at how foreign luxury works. As order 1 noted, these charges and their gendered direction are unevidenced.
- 'Taxing our absentees' is listed (para 29), but the text never describes how absentee landlordism drains Ireland.
- Except for buying native goods, the dynamics of the 'other expedients' (absentee tax, landlord mercy, ending faction) are not described.

- **修订说明**：Revised under the order-4 directive (minor) and the revised orders 0 and 1.  (1) Citations: every location was re-indexed to the 33-paragraph scheme (para 1 = 'It is a melancholy object'): labour trap = para 19; distraint = para 22; tithes = para 21; glut = para 13; cheaper outside Dublin = para 28; incentives = para 26; breeding reserve = para 10; shopkeepers / other expedients = para 29; despair and England = paras 30–31; intergenerational chain and 'useless mouths' = para 32. The old version's references (21, 22, 23, 24, 31, 34, etc.) were off by about two. The required evidence array, with locations, was added.  (2) England: the EngCurb variable, the EngCurb → Work link and rule R11 were removed from the textual model. The text only alludes to England (para 31) and describes no trade mechanism, so the nested England loop now sits in analyst_extensions as external-history extrapolation and is listed as a gap.  (3) L8: the single ReformWill variable is split into ImplWill (implementers' will: landlords, shopkeepers, gentry, rulers), which the text treats as exogenous, and the proposer-side variables Despair and Proposal. The text supports only ImplWill → Despair → Proposal (paras 30–31), so L8 no longer counts as a text-based loop; its closure is moved to analyst_extensions. ImplWill → RentTake is kept as an implicit link (absentee tax, landlord mercy).  (4) Intergenerational transmission: Misery → PoorKids was re-specified. A new variable, HeirMis (the poor condition inherited by the next cohort), carries 'intailing the like, or greater miseries, upon their breed', so the link no longer implies growth in numbers. L3 is now Misery → HeirMis → Misery. PoorKids → Misery (paras 2–3) is kept as a separate burden link and no longer part of L3.  (5) Tithes: ProtExit is now described as Protestants objecting to tithes paid 'to an episcopal curate' (para 21). The wording points to Protestants outside the Established Church (Dissenters), not to Protestants in general.  (6) Alignment with the revised order 0 and order 1 (P15 part b, domestic complicity): added ForLux (foreign-luxury spending, paras 18, 29) and a Money stock ('money a thing unknown', para 22). Added implicit rule R12 and the links ForLux → Money (−), resting on the para 23 contrast; Money → TenAssets (+), from para 32; and the persona's claim ChildPrice → Money (+), from para 23. These are flagged as unquantified, consistent with order 1's finding that the part (b) charges are unevidenced. An extension notes the unresolved balance between structural and domestic blame.  (7) Also noted: the tension between para 14 ('the squire will learn to be a good landlord') and para 22 (distraint), as an unreconciled pair of persona effects. Unchanged: presence level, score 0.4, and loops L1, L2, L4, L5, L6 and L7 in substance. L7's closure link is still marked as implicit. The four scenarios were updated to the new variables and citations.

##### 状态变量

| 名称 | 含义 | 类型 |
|---|---|---|
| RentTake | Landlord extraction from tenants through rent and distraint. The text calls it 'oppression of landlords' (para 32) and says landlords 'have already devoured most of the parents' (para 12). | 流量 |
| TenAssets | What poor tenants own: corn and cattle. The text says these are 'already seized' (para 22). | 存量 |
| Money | Coin available to the Irish poor and in domestic circulation: 'money a thing unknown' (para 22); 'without money or trade' (para 32); money that 'will circulate among our selves' (para 23). | 存量 |
| Misery | Accumulated want among the poor: 'the want of common sustenance, with neither house nor clothes' (para 32). | 存量 |
| HeirMis | The poor condition passed to the next cohort: 'the like, or greater miseries', 'intailed' upon the 'breed for ever' (para 32). It measures transmitted condition, not the number of children. | 存量 |
| PoorKids | The number of children of parents unable to support them. The persona computes an inflow of 120,000 a year (para 6). | 存量 |
| Work | Work and trade available to the poor ('cannot get work', para 19; 'want of work', para 1; 'without money or trade', para 32). | 存量 |
| Nourish | How well young labourers are fed ('pine away from want of nourishment', para 19). | 存量 |
| Strength | Physical capacity to do labour when hired ('have not strength to perform it', para 19). | 存量 |
| Begging | Time mothers spend 'stroling to beg' instead of working (para 1). | 流量 |
| KidExodus | Poor children who grow up to turn thieves, fight for the Pretender in Spain, or 'sell themselves to the Barbadoes' (para 1). | 流量 |
| Deaths | Deaths of the aged, diseased and young labourers 'by cold and famine, and filth, and vermin' (para 19). | 流量 |
| PoorPop | The stock of aged, diseased, maimed and unemployed poor, which the persona calls a 'grievous incumbrance' (para 19). | 存量 |
| Tithes | Tithes paid 'against their conscience to an episcopal curate' (para 21). | 制度/规则 |
| ProtExit | Protestants who 'have chosen rather to leave their country' rather than pay episcopal tithes (para 21). By the wording, these are Protestants outside the Established Church. | 流量 |
| PapShare | The Catholic share of the population. The persona says Popish infants are 'at least three to one' (para 13). | 存量 |
| ChildPrice | The persona's scheme, represented by the market price of a yearling child: about 10s (para 14). | 参数 |
| Care | Maternal care and husbands' restraint 'for fear of a miscarriage', as the scheme is predicted to produce them (para 26). | 流量 |
| Breeding | Marriage and childbearing the scheme is predicted to encourage ('great inducement to marriage', para 26; 'constant breeders', para 24; 20,000 'reserved for breed', para 10). | 流量 |
| ForLux | Spending on foreign luxury and 'foreign fineries' (paras 18, 29), which the text ties to women's 'pride, vanity, idleness, and gaming' (para 29). | 流量 |
| BuyIrish | A resolution to buy only native goods, one of the 'other expedients' (para 29). | 制度/规则 |
| ShopPrice | Shopkeepers cheating and exacting in 'the price, the measure, and the goodness' (para 29). | 流量 |
| ImplWill | Implementers' 'hearty and sincere attempt' to put the expedients into practice (para 30). The implementers are landlords, shopkeepers, gentry and rulers. The text treats this as given and exogenous. | 制度/规则 |
| Despair | The proposer's expectation that reform will fail: 'wearied out', 'utterly despairing of success' (para 31). | 感知/预期 |
| Proposal | The proposer's continued advancing of real expedients, which the persona dismisses as 'vain, idle, visionary thoughts' (para 31). | 流量 |

##### 生成规则

| 编号 | 规则 | 类型 | 来源 |
|---|---|---|---|
| R1 | Landlord oppression, combined with having no money or trade, makes rent impossible to pay. That produces want, and the like or greater miseries are 'intailed' upon the breed 'for ever' (para 32). | 经济 | 原文明示 |
| R2 | Labourers who cannot get work are underfed. Underfed labourers lack the strength to work even when 'accidentally hired', so they stay out of work (para 19). | 行为 | 原文明示 |
| R3 | Distraint: tenants' corn and cattle are already seized for rent. Any new thing 'valuable of their own', including a saleable child, 'by law may be made liable to a distress' and goes toward the landlord's rent (para 22). | 制度 | 原文明示 |
| R4 | Mothers burdened with children spend their time begging instead of working. Children who grow up without work turn thieves, emigrate, join the Pretender's forces, or sell themselves into indenture (para 1). | 行为 | 原文明示 |
| R5 | (Persona's prediction) Once children have a price, maternal 'care and tenderness' rises and marriage is encouraged. Husbands stop beating pregnant wives 'for fear of a miscarriage', and wives compete to bring 'the fattest child to the market' (para 26). A breeding stock is reserved (para 10). | 经济 | 原文明示 |
| R6 | (Persona) When supply rises, as a year after Lent, 'the markets will be more glutted' (para 13). Outside Dublin carcasses 'will be sold somewhat cheaper' (para 28). | 经济 | 原文明示 |
| R7 | (Persona) The surplus poor clear themselves through death. The aged are dying 'as fast as can be reasonably expected', and starving young labourers are 'happily delivered' (para 19). | 行为 | 原文明示 |
| R8 | Episcopal tithes paid against conscience drive Protestants to emigrate. Papists take 'advantage by the absence of so many good Protestants', which raises their share and the persona's fear of the Pretender (para 21). | 制度 | 原文明示 |
| R9 | If a buy-native resolution were taken, shopkeepers 'would immediately unite to cheat and exact' on price, measure and quality (para 29). The resolution's erosion is implied, not stated. | 行为 | 原文明示 |
| R10 | When implementers make no 'hearty and sincere attempt', the proposer is worn out and despairs. He stops offering real expedients and turns to 'this proposal' (paras 30–31). The text does not say how implementers' will itself could change. | 认知 | 原文隐含 |
| R12 | Goods 'of our own growth and manufacture' keep money circulating at home (para 23). Foreign luxury and 'foreign fineries' (paras 18, 29) imply the reverse: money leaves Ireland. | 经济 | 原文隐含 |

##### 因果链接

| 从 | 到 | 极性 | 时滞 | 说明 |
|---|---|---|---|---|
| RentTake | TenAssets | - | short | 'their corn and cattle being already seized' (para 22, R3). |
| TenAssets | RentTake | + | short | Anything tenants own is 'liable to a distress' to 'help to pay their landlord's rent'. The text applies this to the child (para 22, R3). |
| TenAssets | Misery | - | short | Stripped assets mean 'want of common sustenance' (para 32, R1). |
| Misery | TenAssets | - | long | Analyst's closure: want leaves no surplus to rebuild assets, and the text calls paying rent 'impossible' under these conditions (para 32). |
| Money | TenAssets | + | short | 'impossibility of paying rent without money or trade' (para 32); 'money a thing unknown' (para 22). |
| Work | TenAssets | + | short | 'without money or trade' (para 32, R1). |
| ForLux | Money | - | short | Implicit from the para 23 contrast: home-grown goods keep money 'among our selves', so foreign luxury and 'foreign fineries' (paras 18, 29) send it abroad. Magnitude unevidenced (R12). |
| Misery | HeirMis | + | long | 'intailing the like, or greater miseries, upon their breed for ever' (para 32). This is transmission of the condition, not growth in numbers. |
| HeirMis | Misery | + | long | The next cohort, grown up, becomes the poor parents of the following generation ('for ever', para 32). Closing the generational turnover is the analyst's step. |
| PoorKids | Misery | + | short | The children are 'a very great additional grievance' on parents 'as little able to support them' (paras 2–3). |
| PoorKids | Begging | + | none | Mothers 'followed by three, four, or six children' must beg sustenance (para 1, R4). |
| Begging | Work | - | none | Mothers, 'instead of being able to work for their honest livelihood', spend 'all their time' begging (para 1, R4). |
| Work | KidExodus | - | long | Children 'turn thieves for want of work, or leave their dear native country' (para 1, R4). |
| Work | Nourish | + | short | 'They cannot get work, and consequently pine away from want of nourishment' (para 19, R2). |
| Nourish | Strength | + | short | Underfed labourers lose strength (para 19, R2). |
| Strength | Work | + | short | When hired, 'they have not strength to perform it' (para 19, R2). |
| Misery | Deaths | + | short | 'dying, and rotting, by cold and famine, and filth, and vermin' (para 19, R7). |
| Deaths | PoorPop | - | none | Persona: death eases the nation of the 'incumbrance' (para 19, R7). |
| PoorPop | Misery | + | short | Persona's framing: the poor are a 'grievous incumbrance' (para 19), and a million people 'whose whole subsistence put into a common stock, would leave them in debt' (para 32). |
| Tithes | ProtExit | + | long | Protestants leave rather than 'pay tithes against their conscience to an episcopal curate' (para 21, R8). |
| ProtExit | PapShare | + | long | Papists take 'advantage by the absence of so many good Protestants' (para 21, R8). |
| ChildPrice | PapShare | - | long | Persona: Popish infants are 'three to one', so the scheme lessens 'the number of Papists' (paras 13, 21). |
| ChildPrice | TenAssets | + | short | Persona: tenants 'will have something valuable of their own', which is immediately distrainable (para 22). |
| ChildPrice | Money | + | short | Persona: 'the money will circulate among our selves'; the mother gets '8s neat profit' (paras 14, 23). |
| ChildPrice | Care | + | short | Persona: more 'care and tenderness of mothers'; husbands refrain 'for fear of a miscarriage' (para 26, R5). |
| Care | PoorKids | + | short | Fewer miscarriages mean more infants reaching market (para 26, R5). |
| ChildPrice | Breeding | + | long | Persona: 'a great inducement to marriage' (para 26); 'constant breeders' gain 8s a year (para 24). |
| Breeding | PoorKids | + | long | More marriages and births enlarge the infant inflow. The breeding reserve is 20,000 (para 10). |
| PoorKids | ChildPrice | - | short | Persona: higher supply after Lent means 'the markets will be more glutted' (para 13); cheaper outside Dublin (para 28) (R6). |
| BuyIrish | ShopPrice | + | short | Shopkeepers 'would immediately unite to cheat and exact upon us' (para 29, R9). |
| ShopPrice | BuyIrish | - | short | Implicit: gouging erodes the resolution. Shopkeepers 'could never yet be brought to make one fair proposal of just dealing' (para 29). |
| ImplWill | Despair | - | long | With no 'hearty and sincere attempt' (para 30), the proposer is 'wearied out' and 'utterly despairing' (para 31). ImplWill enters as an exogenous input. |
| Despair | Proposal | - | long | The despairing proposer abandons 'vain, idle, visionary thoughts' for 'this proposal' (para 31, R10). |
| ImplWill | RentTake | - | long | Implicit: the expedients include 'taxing our absentees' and 'teaching landlords to have at least one degree of mercy' (para 29). |

##### 反馈回路

| 编号 | 类型 | 路径 | 运作机制 |
|---|---|---|---|
| L1 | 增强 | Work、Nourish、Strength、Work | The labour poverty trap. Para 19 states each link in one sentence: no work leads to starvation, which leads to no strength, which means no work even when 'accidentally hired'. The sentence itself comes back to its starting point; formalising the loop is the analyst's step. Running in the vicious direction, it drives young labourers toward collapse, which the persona calls relief ('happily delivered from the evils to come'). |
| L2 | 增强 | TenAssets、Misery、TenAssets | Asset lock-in at the floor. Stripped assets ('corn and cattle being already seized', para 22) mean want. Want makes accumulation and rent payment 'impossible' (para 32). The two negative links make a reinforcing lock-in. The links come from the text; the closure is reconstructed. |
| L3 | 增强 | Misery、HeirMis、Misery | Intergenerational transmission with a long delay. The poor condition is 'intailed' upon the 'breed for ever' (para 32), and each cohort becomes the next generation of poor parents. This is the text's most explicit generative claim. It explains the persistence of the 'melancholy object' (para 1) as a self-reproducing pattern rather than a one-off shock. The loop carries the condition from one generation to the next; numbers are handled separately through PoorKids. |
| L4 | 调节 | RentTake、TenAssets、RentTake | The extraction ceiling. Rent strips assets, and any seizable asset invites distraint (para 22). The loop settles when tenants are stripped to nothing ('devoured most of the parents', para 12). Anything new the poor acquire, the child included, is pulled back down to that floor. This is why, in the text's own logic, the scheme's '8s neat profit' cannot raise tenants' welfare. |
| L5 | 调节 | PoorPop、Misery、Deaths、PoorPop | The persona's Malthusian 'solution'. Surplus poor raise misery, misery raises deaths, and deaths reduce the surplus 'as fast as can be reasonably expected' (para 19). The balancing loop holds the system at a stable equilibrium of mass misery instead of resolving it. |
| L6 | 调节 | PoorKids、ChildPrice、Breeding、PoorKids | The scheme's market loop as the persona predicts it. A price encourages breeding (paras 24, 26), more infants glut the market (para 13), and the price falls. A parallel balancing path runs through Care (ChildPrice → Care → PoorKids → ChildPrice). The persona states each link separately and never follows their combined effect. |
| L7 | 调节 | BuyIrish、ShopPrice、BuyIrish | Policy resistance to a real expedient. A buy-native resolution invites collusive gouging by shopkeepers (para 29), which wears the resolution down. The second link is implied by 'could never yet be brought to make one fair proposal of just dealing'. This is the clearest piece of feedback-like reasoning about real reform in the text. The resisters are themselves implementers, a concrete instance of low ImplWill. |

##### 情景推演

| 情景 | 演化轨迹 | 涌现效应 |
|---|---|---|
| Status quo: no reform and no scheme (the conditions in paras 1, 19, 22 and 32) | Short run: mothers beg, children wander, and young labourers starve out of work (L1). Medium term: distraint holds tenant assets at the floor (L2, L4), and Money stays 'a thing unknown', drained in part by foreign luxury (R12, magnitude unknown). The excess poor are removed through death (L5) and through theft, emigration and indenture (KidExodus). Long term: the poor condition passes to each new cohort (L3), so every year another inflow of about 120,000 poor children enters the same conditions. | The balancing loops (death, emigration) stabilise the problem rather than fix it. The result is a steady-state misery maintained by mortality, which the persona can describe as proceeding 'as fast as can be reasonably expected'. Persistence comes from the structure, not from any one-off event. |
| The persona's scheme implemented, as a thought experiment using the text's own causal claims | Short run: mothers receive about 8s, and care and husbands' restraint rise (para 26). Soon after, the child is 'liable to a distress' (para 22), so the new income flows to rent (L4). That contradicts the persona's claim that the squire 'will learn to be a good landlord' (para 14). Medium term: marriage and breeding inducements and the 20,000 breeding reserve raise births (L6), the market 'gluts' after Lent (para 13), and the price falls. Long term: the drivers (RentTake, missing Work and Money) are untouched, so L1–L3 keep running for the surviving population. | Policy resistance on the scheme's own terms. Its declared aim of depopulation (para 29) is offset by its breeding incentives, and its promised relief is absorbed by the extraction ceiling. It only extends what landlords can devour, now to the children themselves. This matches order 1's finding that the aims are inconsistent, now shown in dynamic form. |
| A real expedient tried alone: a buy-native resolution without honest dealing (para 29) | Short run: demand for Irish goods rises, and money circulates at home (R12). Shopkeepers then collude to raise price and cut measure and quality (L7). The resolution erodes and the attempt is seen to fail. The proposer, already 'wearied out', despairs further and stops proposing (ImplWill → Despair → Proposal, paras 30–31). | The reform is defeated by actors inside the system who should gain from it. In the text this failure deepens the proposer's despair. It does not feed back onto implementers' will, which the text holds fixed. The expedients stay unattempted without the text having to claim they would not work. |
| Episcopal tithes kept in place while dissenting Protestant emigration continues (para 21) | Over a long horizon, Protestants unwilling to pay tithes 'to an episcopal curate' leave, and the Papist share rises. The persona's fear of the Pretender grows, and he reaches for the slaughter of Popish infants to correct the drift (paras 13, 21). | The ruling order's own institution (episcopal tithes) produces the demographic outcome it fears. The persona treats the symptom (PapShare) with a far worse intervention and leaves the cause (Tithes) alone. |

##### 非预期后果

- Scheme income is captured by rent. The child, as 'something valuable of their own', becomes 'liable to a distress' to 'pay their landlord's rent' (para 22). This undercuts the persona's claim that the squire will become 'a good landlord' (para 14).
- Breeding incentives ('great inducement to marriage', para 26; 20,000 'reserved for breed', para 10; 'constant breeders', para 24) work against the depopulation the persona calls 'one principal design' (para 29).
- Higher supply gluts the market (para 13) and lowers the 10s price that the mother's '8s neat profit' depends on (para 14).
- A buy-native reform would trigger shopkeepers to 'cheat and exact', defeating it (para 29).
- Episcopal tithes push Protestants to emigrate, which raises the Papist share the persona fears (para 21).
- The scheme claims to prevent abortion and infanticide (para 5), but it turns infant killing into a systematic, priced practice.

##### 杠杆点

| 要点 | 原因 |
|---|---|
| Lower RentTake: tax absentees, and make landlords show 'at least one degree of mercy' (para 29) | RentTake drives the extraction ceiling (L4) and keeps TenAssets locked at the floor (L2). Unless it falls, any income gain, the scheme's included, is pulled back down. |
| Raise Work and Money through 'our own growth and manufacture' and rejecting 'foreign luxury' (paras 23, 29), together with honest shopkeeping | Work is the entry point to the L1 trap and to KidExodus, and Money conditions rent payment (para 32). But the text shows the buy-native lever fails without honest dealing (L7), so the two must go together. The size of the foreign-luxury drain is unevidenced. |
| ImplWill: a 'hearty and sincere attempt' by landlords, shopkeepers, gentry and rulers (para 30) | The text names this as the binding constraint and makes 'some glympse of hope' the condition for discussing reform at all. It treats ImplWill as exogenous and says nothing about how to move it. It is a leverage point the text identifies but gives no handle on. |
| Episcopal tithes (para 21) | They are the upstream cause of the demographic drift that the persona tries to correct downstream with slaughter. |

- **文本模型 vs 重建模型**：The text gives linear causal sentences, not a model. The parts it supplies: - the oppression → want → 'intailed' misery chain (para 32); - the starvation and strength sequence (para 19); - distraint of any new asset (para 22); - incentive predictions (paras 10, 24, 26); - market glut and regional price differences (paras 13, 28); - money circulation versus foreign goods (paras 23, 29); - shopkeeper collusion (para 29); - tithe-driven Protestant emigration (para 21); - the proposer's despair at implementers' inaction (paras 30–31).  The text never closes these into loops, quantifies delays, or lets a mechanism react back on itself. The persona lists effects as separate 'advantages' and never runs them together. That is how he can promise both a kinder squire (para 14) and distraint of the child (para 22), and both breeding and depopulation.  The reconstruction connects the parts into seven loops. The reinforcing traps (L1–L3) explain persistence. The balancing loops (L4, L5, L7, and L6 for the scheme's market) explain why the system holds at a misery equilibrium and why schemes and reforms are absorbed.  Two text-level limits are kept rather than smoothed over. First, implementers' will is exogenous in the text, so the despair 'spiral' is only an open chain. Second, England appears only by allusion, so no England mechanism enters the textual model; both of these sit in analyst_extensions.  The satire depends, in a sense, on the persona's lack of systems thinking: a ledger of one-off gains stands in for a system that would swallow them. Loop closures and polarities are the analyst's. The individual links are cited from the text.


### 分析者延伸（非原文内容，与上文严格分开）

| 要点 | 判定依据 |
|---|---|
| Reversal hypothesis. Suppose RentTake fell (absentee tax, landlord mercy) together with honest native trade. L1 and L2 could then flip from vicious to virtuous: work builds strength, strength brings more work, and assets accumulate. L3 runs across generations, so the effect would show only over decades. That 'worse-before-better' gap may help explain why rulers did not attempt it. | Analyst's dynamic extrapolation from the expedients listed in para 29 and from loops L1–L3. The text states no trajectory for reform. |
| Despair spiral (the old L8, closed only by the analyst). Hypothesis: ProposerDespair → fewer real proposals → less public pressure on implementers → ImplWill stays low → more despair. This would make the loop reinforcing. The text supplies only the first two links (ImplWill → Despair → Proposal, paras 30–31). It never claims that proposals affect implementers' will, and it treats ImplWill as given. | Analyst closure of the para 30–31 chain. The Proposal → ImplWill link is not in the text. |
| England as a higher-level extraction loop nesting the landlord loop: English trade restrictions → less Irish trade → less Work and Money → tenants unable to pay → the landlord-level squeeze intensifies. The text alludes to England ('disobliging England', 'eat up our whole nation', para 31) but describes no such mechanism. Accordingly the earlier EngCurb → Work link and rule R11 are removed from the textual model and kept here. | External history (the Woollen Act 1699, Navigation Acts) plus the allusions in para 31. Not stated in the text. |
| Absentee landlordism as a drain on money: rents remitted abroad leave 'money a thing unknown' at home (para 22). This would sit alongside the foreign-luxury drain (R12) and explain why the persona values money that 'will circulate among our selves' (para 23). | Inference connecting the 'taxing our absentees' expedient (para 29) to paras 22–23, plus external economic history. The text never links absentees to the money stock. |
| Structurally, the scheme looks like the 'shifting the burden' systems archetype. A symptomatic fix (turning children into income) is applied while the fundamental fix (cutting extraction, building trade, curbing drains) is left alone. In this text the fundamental fix is blocked by exogenous implementer will rather than eroded by the symptomatic fix, so the archetype fits only partly. | External systems-dynamics archetype (Senge), mapped onto the text's links. |
| In the reconstructed model, the domestic-drain links (ForLux, ShopPrice) carry blame onto women, consumers and traders. The structural links (RentTake, absentees) carry it onto landlords. The text gives no magnitudes for either, so the model cannot say which dominates. That is exactly the question order 1's test on P15(b) leaves open. | Analyst comparison, following order 1's asymmetric-scrutiny finding and order 4's note on unaudited blame-shifting. |


_本阶共 2 个版本，以上为最终版。_


## 三阶 · 学习理性

> 固定：元规则（更新机制、损失函数）　｜　开放：规则与模型本身
>
> 哪些规则应当由数据与误差来修订？怎样设计持续学习的闭环？


> **原文在场判定：◐ 隐性**　The text never discusses updating a model from data or error. It does contain a few locatable pieces of a revision process, all voiced by the persona and all ironic. Paragraphs use the 33-paragraph index (para 1 = 'It is a melancholy object'). (1) Para 4: rival projectors' schemes are rejected for errors in their 'computation', so models are judged by arithmetic error. (2) Para 6: the persona flags doubt about one of his own parameters ('I apprehend there cannot be so many'). (3) Para 17: a friend's 'refinement' (eating 12–14-year-olds) is weighed against an experiential report, a public-loss criterion and a cruelty objection, then rejected. One candidate rule is compared with another. (4) Para 30: a gate for reopening discussion of the real expedients: 'some glympse of hope' of a 'hearty and sincere attempt'. (5) Para 31: after years of fruitless proposing, the persona switches strategy. He filters options by whether they are 'full in our own power' and incur 'no danger in disobliging England'. (6) Para 32: a criterion for replacing his scheme ('equally innocent, cheap, easy, and effectual'). The 'ask the parents' challenge in para 32 is rhetorical with a presupposed answer, not a data source. None of these is set up as an ongoing loop with signals and update rules. The learning is a parody of policy updating under non-implementation. Presence is implicit and thin, matching the order-0 routing score of 0.25.
>
> - “grossly mistaken in their computation”
> - “although I apprehend there cannot be so many”
> - “some hearty and sincere attempt to put them into practice”
> - “wearied out for many years with offering vain, idle”
> - “full in our own power”
> - “no danger in disobliging England”
> - “equally innocent, cheap, easy, and effectual”

- **本阶结论**：Order 3 is implicit and thin. The text gives an ironic outline of learning from failure, not a learning loop. The persona rejects rival projectors for computational error (para 4), hedges one parameter (para 6), and tests and rejects a rival rule, the 12–14-year-old refinement (para 17). His central update does not misdiagnose the problem. He correctly locates the failure of reform in the absence of any 'hearty and sincere attempt' (para 30). What he does with that diagnosis is the flaw: he gives up on changing the will of those who would have to act. He restricts himself to options 'full in our own power' that incur 'no danger in disobliging England' (para 31), and so treats the power structure as an unrevisable parameter. The result is single-loop, constraint-fixing learning. The action is replaced, while the constraint that produced the failure is held fixed, and a monstrous option is the only one left in the feasible set. His conditions for further revision are rigged or unreachable: a rival must be 'equally innocent' (para 32), and the reform gate needs a 'glympse of hope' he has already given up on (para 30). His predictions (carcass volumes, post-Lent glut, 8s profit, behavioural effects, shopkeeper collusion) are stated but never fed back as error signals. The fixed meta-criterion ('fair, cheap and easy', para 2; 'no expence and little trouble', para 31) is not questioned at this order.

##### 文本在本阶的运作强度

- **得分**：0.25
- **说明**：Revision appears only in the persona's account of switching strategy and in his stated conditions for replacing the scheme or reopening the question, all ironic. There are no ongoing signals, error measurement or update mechanisms. This matches the implicit rating and the order-0 routing.

##### 原文证据

| 引文 | 位置 | 支撑 |
|---|---|---|
| I have always found them grossly mistaken in their computation | para 4 | Rival models are judged and rejected on computational error, a rudimentary error criterion |
| although I apprehend there cannot be so many under the present distresses | para 6 | The only explicit hedge on one of the persona's own parameters (the 30,000 self-sufficient couples) |
| my American acquaintance assured me from frequent experience | para 17 | An experiential report is used to test and reject the rival 12–14-year-old rule |
| hath always been with me the strongest objection against any project | para 17 | The cruelty guardrail, invoked against the refinement and never against the main scheme |
| I shall now therefore humbly propose my own thoughts | para 8 | Opens the proposal, which the persona hopes 'will not be liable to the least objection'; revision is closed off in advance |
| I can think of no one objection, that will possibly be raised | para 29 | The one objection (depopulation) is then absorbed as 'one principal design'; a counterexample is redescribed as a goal |
| till he hath at least some glympse of hope | para 30 | Conditional gate for reopening the expedients; failure is located in will, not content |
| some hearty and sincere attempt to put them into practice | para 30 | The persona's diagnosis: the expedients are unattempted, not shown to fail |
| wearied out for many years with offering vain, idle, visionary thoughts | para 31 | Strategy switch after long non-uptake |
| full in our own power, and whereby we can incur no danger in disobliging England | para 31 | The option filter: the power structure (elite will, England) is held fixed as a constraint |
| which shall be found equally innocent, cheap, easy, and effectual | para 32 | Replacement criterion for the scheme; 'innocent' is a bar the incumbent itself cannot clear |
| first ask the parents of these mortals | para 32 | A rhetorical challenge whose answer the persona supplies himself; not a data source |
| the markets will be more glutted than usual | para 13 | A stated, checkable prediction that is never tied to any revision |

##### 缺口与盲区

- No continuing feedback loop. None of the persona's predictions (carcass volumes, 8s profit, behavioural effects) comes with a plan to observe outcomes and revise.
- The text does not say how a 'hearty and sincere attempt' (para 30) would be detected, or by whom, so the reopening gate cannot be put into practice.
- Implementers' will (landlords, shopkeepers, gentry, consumers, rulers) is treated as given. The text never considers what would change it, so the variable the persona himself identifies as binding is never a learning target. This is consistent with order 2, where ImplWill is exogenous.
- The rival projectors' 'computation' errors (para 4) are asserted, not shown, so the error criterion cannot be checked.
- The text distinguishes 'not attempted' from 'failed' only implicitly, by the wording of para 30. It never states the distinction as a rule for weighing evidence.
- At the author level the text gives no account of how the real expedients (para 29) should be piloted, evaluated or adjusted.
- There are no data on the real extractive mechanisms (rents, absentee remittances, trade restrictions) or on the size of the domestic drains, against which any policy could be judged.

- **修订说明**：Revised under the order-4 directives and the revised orders 0–2.  (1) Major: the 'wrong lesson / misattribution' diagnosis is removed throughout and replaced. Earlier versions said the persona blamed the content of reforms for an implementation failure, which contradicts para 30 ('some hearty and sincere attempt') and order 1's A2, where 'impossible' turns out to mean 'not willed'. The new reading is this. The persona locates failure correctly in absent will. His update is to give up on changing elite will and to keep only options 'full in our own power' that incur 'no danger in disobliging England' (para 31). The learning failure is that he fixes the power structure as an unrevisable parameter, which is single-loop, constraint-fixing learning. This changes the summary, text_self_revision, the method of the second update rule, the learning_risks entry '其他' (now constraint-fixing / single-loop, not misattribution) and the double-loop extension. Two quotes were added to presence: 'full in our own power' and 'no danger in disobliging England'. A new extension notes that the filter also treats domestic actors' will as fixed, in line with order 1's P15(b).  (2) The fidelity-check extension is kept but reframed. It now helps readers separate 'not attempted' from 'failed'; it no longer corrects the persona.  (3) Minor: 'ask the parents' (para 32) is recast as a rhetorical device with a presupposed answer, in which the poor never speak. It was removed from signals. The experiment entry and F6 now state that the answer is presupposed, and the analyst extension frames real testimony as a missing instrument.  (4) Citations re-indexed to the 33-paragraph scheme: refinement = para 17; Psalmanazar = para 18; grave author = para 13; American = paras 9 and 17; reopening gate = para 30; strategy switch = para 31; replacement criterion and parents = para 32; other expedients = para 29; pre-emptive 'least objection' = para 8. An evidence array with locations was added. Presence quotes were trimmed to 60 characters or fewer.  (5) Aligned with order 2: L8 is no longer cited as a text loop, because order 2 reclassified the despair chain as an open chain with ImplWill exogenous. The 反馈延迟 risk was rewritten accordingly. The pilot extension now cites L4 and L7, and a gap and an extension on will as an exogenous, un-learned variable were added. The uncertain element on expedients now lists the full para 29 set.  Unchanged: presence level, score 0.25, the predictions F1–F5, the parameter and rule uncertainties, the 探索不足, 数据偏差 and 古德哈特定律 risks in substance, and the biographical and authority-joke extensions.

##### 待学习对象

| 对象 | 层级 | 当前信念 | 不确定原因 |
|---|---|---|---|
| Number of couples able to maintain their own children (the 30,000 subtracted in para 6) | 参数 | 30,000, granted for the sake of argument, though the persona thinks the true number is probably lower | The persona hedges it himself ('although I apprehend there cannot be so many under the present distresses of the kingdom', para 6). This is the only place he openly flags uncertainty in one of his own parameters. |
| Demand and price for infant carcasses | 参数 | About 10s a carcass (para 14); about 1,000 Dublin families as constant customers; Dublin takes 20,000 carcasses and the rest of the kingdom 80,000 (para 28) | These are framed as belief and supposition, not observation: 'I believe no gentleman would repine to give ten shillings' (para 14); 'Supposing that one thousand families...' (para 28). The persona also expects price variation: 'glutted' markets after Lent (para 13) and 'somewhat cheaper' outside Dublin (para 28). |
| Which age cohort the scheme should use (one-year-olds vs the friend's 12–14-year-olds) | 规则 | One-year-olds; the 12–14 'refinement' is rejected (para 17) | A rival rule was proposed by 'a very worthy person'. It had to be weighed against reported experience (the American's 'frequent experience' that the males are 'tough and lean'), against public loss (the females 'would become breeders') and against a cruelty objection (para 17). |
| Whether the 'other expedients' would work: absentee tax, native goods, rejecting foreign luxury, curing women's vanity and gaming, parsimony, patriotism, ending faction, not selling 'country and consciences', landlord mercy, honest shopkeepers (para 29) | 模型结构 | Not worth discussing, because there is no 'glympse of hope' of a 'hearty and sincere attempt' (para 30) | The persona's stated reason is non-implementation, not evidence of failure. Their real efficacy is untested and left open, conditional on future signs of sincere attempt (para 30). |
| Correctness of rival projectors' schemes | 模型结构 | All 'grossly mistaken in their computation' (para 4) | Asserted on the strength of the persona's years of having 'maturely weighed' them. No specific error is shown. |

##### 可检验预测

| 编号 | 预测 | 指标 | 时间尺度 |
|---|---|---|---|
| F1 | (Persona, para 28) Dublin will take about 20,000 carcasses a year and the rest of the kingdom about 80,000, sold somewhat cheaper outside Dublin. | Annual carcass sales by region; regional price differential | Annual (as stated) |
| F2 | (Persona, para 13) A year after Lent the markets will be 'more glutted than usual', because more children are born about nine months after Lent. | Seasonal supply volume (peak around March) | Seasonal, within one year |
| F3 | (Persona, para 14) A mother clears 'eight shillings neat profit': about 10s sale price minus about 2s nursing cost. | Net income per child sold | Per year-long nursing cycle |
| F4 | (Persona, para 26) The scheme will increase marriage, maternal 'care and tenderness', 'honest emulation' among wives over 'the fattest child', and husbands' restraint toward pregnant wives. | Marriage rate; reported wife-beating; child weight at sale | 'soon' (para 26) |
| F5 | (Persona, about a real expedient, para 29) If a buy-native resolution were taken, shopkeepers 'would immediately unite to cheat and exact upon us in the price, the measure, and the goodness'. | Price, measure and quality of native goods after the resolution | 'immediately' |
| F6 | (Persona, para 32) Poor parents, if asked, would think it 'a great happiness to have been sold for food at a year old'. This is stated as a presupposed answer inside a rhetorical challenge, not as an open prediction to be checked. The persona supplies the answer and the parents never speak. | None given; the answer is assumed rather than sought | 'at this day' (immediate) |

##### 反馈信号

| 信号 | 来源 | 频率 |
|---|---|---|
| Child sale prices on 'the exchange' (no saleable value under 12; at most £3 2s 6d at 12) | 'our merchants' (para 7) | Not specified; one-off testimony |
| How often children under six manage to live by theft ('never knew above one or two instances') | 'a principal gentleman in the county of Cavan' (para 6) | One-off testimony |
| Edibility and quality of flesh by age and sex | 'a very knowing American', reporting 'from frequent experience' (paras 9, 17) | Not specified; anecdotal and cumulative ('frequent') |
| Seasonal birth pattern after Lent | 'a grave author, an eminent French physician' (para 13) | Seasonal |
| Evidence of any 'hearty and sincere attempt' to put the other expedients into practice | Conduct of those named in para 29: landlords, absentees, women, factions, shopkeepers, and the political nation generally (paras 29–30) | Not specified; this is the condition for reopening the question |

##### 更新规则（元规则）

| 触发条件 | 更新对象 | 方法 |
|---|---|---|
| A rival scheme is put forward and 'found equally innocent, cheap, easy, and effectual', and its authors have first answered the persona's two points: how to feed 100,000 'useless mouths', and what the parents would say (para 32) | The whole scheme, i.e. the main policy rule | Rule replacement through a comparative test against fixed criteria, with the burden of proof on the challenger. Ironically, 'innocent' cannot apply to the incumbent scheme at all, and the second point carries an answer the persona has already supplied. |
| Many years in which proposals met no 'hearty and sincere attempt' ('wearied out for many years ... utterly despairing of success', paras 30–31) | Policy strategy: drop the expedients that depend on others' changed conduct and adopt this scheme | Constraint-fixing strategy switch. The persona keeps his correct diagnosis that failure lies in absent will (para 30). Instead of making that will a target, he treats it, along with England's power, as an unrevisable parameter. He then filters the option set to what is 'full in our own power' and incurs 'no danger in disobliging England' (para 31). The action changes and the constraint stays. |
| 'some glympse of hope, that there will ever be some hearty and sincere attempt' at the other expedients (para 30) | Whether the excluded expedients are readmitted to discussion | A conditional gate: the expedients return to the agenda only when a signal of implementation appears. No detection procedure is given. |
| Computational error found in a projector's scheme ('grossly mistaken in their computation', para 4) | Whether a rival scheme is accepted or rejected | Rejecting a model on error, judged by arithmetic accuracy |
| A refinement of the scheme is offered: eating 12–14-year-olds (para 17) | Which cohort the scheme applies to | Weighing the candidate rule against an experiential report (tough, lean flesh), a public-loss criterion (future breeders) and a cruelty objection, then rejecting it |

##### 自适应策略

| 策略 | 调整依据 | 护栏 |
|---|---|---|
| (Persona) Keep the real expedients off the agenda for now, and readmit them once implementation seems possible | Signs of a 'hearty and sincere attempt' by those whose conduct the expedients require (paras 29–30) | 'let no man talk to me of these and the like expedients' until that signal appears (para 30). This is an exclusion rule, not a safety guardrail. |
| (Persona) Evaluate proposed refinements of the scheme case by case | Reported experience of flesh quality, effect on future breeding stock, and the prospect that 'scrupulous people might be apt to censure such a practice' (para 17) | Cruelty, which 'hath always been with me the strongest objection against any project' (para 17). It is invoked against the 12–14 refinement and never against the main scheme, a selective guardrail the text exposes. |

##### 主动实验

| 设计 | 可学到 |
|---|---|
| (Persona's challenge, para 32) Before answering the scheme, critics should 'first ask the parents of these mortals' whether they would not think it 'a great happiness to have been sold for food at a year old'. This is a rhetorical device, not a data-gathering procedure. The persona states the expected answer himself, and the parents are never heard. | Nothing new by design, because the answer is presupposed. Its rhetorical effect is to list the parents' miseries: 'the oppression of landlords, the impossibility of paying rent without money or trade, the want of common sustenance' (para 32). The list points the reader at the causes rather than supporting the scheme. The text does not give the victims a voice. |

- **文本自身的可修正性**：The persona stages openness but closes off revision. He announces in advance that his proposal will 'not be liable to the least objection' (para 8) and later that he 'can think of no one objection' except depopulation. He absorbs that one by declaring it 'one principal design' (para 29), so a counterexample becomes a goal. His only parameter doubt is minor (the 30,000 self-sufficient couples, para 6). His conditions for revision look open but are rigged. A rival must be 'equally innocent', a standard his own scheme fails, and must first answer two loaded challenges, one of them with an answer he supplies (para 32). The real expedients may return only on a 'glympse of hope' of sincere implementation (para 30), which he has already given up on.  His one real act of updating does not misread the evidence. He knows the expedients were never sincerely attempted (para 30). Having diagnosed absent will, he declines to treat that will as revisable. He narrows the option set to what is 'full in our own power' and incurs 'no danger in disobliging England' (para 31). That is constraint-fixing: the power structure is held constant, and the only 'feasible' remedy left is monstrous.  At the author level the work makes no stated revision. The 'other expedients' passage (para 29), though, puts back on the page the agenda the persona has set aside, so the text invites the reader to reject the persona's fixed constraint. Revising the objective itself (usefulness to 'the publick') belongs to order 4 and is not done here.

##### 学习风险

| 风险 | 说明 |
|---|---|
| 探索不足 | The persona refuses even to discuss the untried expedients ('let no man talk to me of', paras 29–30), so the reforms that might be most valuable are never tested and no way of getting them attempted is explored. Countermeasure within the text's own logic: keep untried options in the candidate set and treat 'never attempted' as missing data, not as evidence for pruning. |
| 数据偏差 | The persona's evidence base is hearsay from interested or dubious sources: an anonymous 'knowing American' (paras 9, 17), an unnamed 'grave author' (para 13), 'our merchants' (para 7), a Cavan gentleman (para 6), and Psalmanaazor reported at second hand (para 18). The affected population is invoked only in para 32, where the persona supplies their answer. Any update on these signals is skewed toward elite and market views. |
| 古德哈特定律 | The Sixth advantage predicts 'honest emulation among the married women, which of them could bring the fattest child to the market' (para 26). Once child weight or price becomes the target, 'care and tenderness' is optimised as fattening. The text presents this collapse of proxy into target without comment. |
| 反馈延迟 | Slow feedback was read as permanent. After 'many years' with no sincere attempt, the persona moves from 'not yet' to 'never' ('utterly despairing of success', para 31). The reopening gate then asks for hope that there 'will ever be' an attempt (para 30). This is the inductive step order 1 assessed in A9. In the text the despair is an open chain, not a closed loop (order 2: ImplWill → Despair → Proposal). Countermeasure: set an explicit review horizon instead of an open-ended verdict. |
| 其他 | Constraint-fixing, or single-loop learning. The persona diagnoses the binding variable correctly: the absence of a 'hearty and sincere attempt' (para 30). He then holds that variable fixed, together with England's power. He searches only options 'full in our own power' with 'no danger in disobliging England' (para 31) and replaces the action rather than revising the constraint. The error does not lie in attributing failure. It lies in treating the power structure as an unrevisable parameter, which drives the search toward a monstrous option. Countermeasure: list the constraints openly and ask which of them are revisable before narrowing the option set. |


### 分析者延伸（非原文内容，与上文严格分开）

| 要点 | 判定依据 |
|---|---|
| Double-loop reading. The persona's switch is single-loop learning. He changes the action (from reform to the scheme) and keeps the governing constraints fixed: options must be 'full in our own power', 'cheap, easy', and carry 'no danger in disobliging England'. His own diagnosis points at the variable that would need to move: the 'hearty and sincere attempt' of those with power. Double-loop learning would make that constraint, the power and will structure, the object of revision instead of an unrevisable parameter. Questioning the objective itself (usefulness to 'the publick') is left to order 4. | External framework (Argyris and Schön, single- vs double-loop learning) applied to paras 30–32 |
| Irony in the 'full in our own power' filter. Several para 29 expedients are within Ireland's own power: buying native goods, rejecting foreign luxury, quitting faction, honest dealing. The persona still sets them aside because the domestic actors' will is absent. 'In our own power' therefore comes to mean 'requiring no one's conduct to change'. The constraint being fixed includes the will of Irish gentry, consumers and traders as well as of landlords and England. This fits order 1's two-part indictment (P15 a/b). | Analyst inference from paras 29–31 together with order 1 P15 |
| Designed learning loop for the real expedients. Pilot an absentee tax (5s in the pound) and a native-goods resolution in one county or in Dublin. Pair the buy-native pilot with inspection of shopkeepers' price and measure, to counter the collusion the text predicts (F5, order-2 L7). Track rents collected, distraints, child mortality, begging counts and emigration (order-2 L4 and the KidExodus flow). Expand, revise or drop each measure according to its observed error against targets fixed in advance. | Analyst design built on the para 29 list and order-2 loops L4 and L7; not in the text |
| Learning aimed at will itself. Because the binding variable is implementers' will, a real loop would need signals for it: public commitments, enacted measures, compliance rates among landlords and traders. It would also need levers on it, such as legal obligation or public accountability. The text treats will as exogenous and offers neither. | Analyst design addressing the ImplWill gap identified in order 2 and in paras 30–31 |
| Evidence-classification guardrail for readers. Before treating a reform as 'vain', record whether it was actually implemented (a fidelity check). Only reforms that were implemented and then failed count as negative evidence on efficacy. The persona already knows the expedients were never attempted (para 30). The check is meant to make that distinction explicit for readers and policymakers, who might otherwise read 'visionary' (para 31) as 'proven ineffective'. | Analyst design based on the para 30 distinction; consistent with order 1's A2 assessment |
| The 'ask the parents' challenge as a missing instrument. In para 32 the persona answers on the parents' behalf, so the poor never speak. Systematic testimony from tenants and labourers about rent, distraint and want would be the signal source the text gestures at but does not use. It would also counter the elite-hearsay bias of the persona's evidence. | Analyst extension of para 32; the text presents only a presupposed answer |
| Biographical context. Swift had himself argued for several of the 'other expedients', for example in A Proposal for the Universal Use of Irish Manufacture (1720) and the Drapier's Letters (1724–25). The persona's 'wearied out for many years' can be read as the author's self-parody of his own unheeded reform efforts. | External historical knowledge; not stated in the text |
| Several of the persona's 'authorities' are commonly identified as jokes: Psalmanazar (para 18) as a known impostor, and the 'grave author' (para 13) as Rabelais. The signal set is deliberately poisoned, so any update based on it is meant to look unreliable. | External scholarship; the text names Psalmanazar but not Rabelais |


_本阶共 2 个版本，以上为最终版。_


## 四阶 · 反身理性

> 固定：仅“可修订”这一能力　｜　开放：目标、框架、观察者
>
> 为什么优化这个目标？谁定义了问题？观察者如何塑造了对象？本分析自身有何偏差？


> **原文在场判定：● 显性**　The text carries out reflexive work on its own goal, frame and observers, mainly through irony. In several places it breaks frame enough to be located directly. All paragraph numbers use the shared 33-paragraph index, with para 1 = 'It is a melancholy object'. (1) The goal. The persona states it plainly: 'making them beneficial to the publick' (title) and 'sound and useful members of the commonwealth' (para 2). It ends by listing who benefits, including 'giving some pleasure to the rich' (para 33). The scheme then derives a monstrous conclusion from that goal, which turns the goal itself into the target. (2) Who defines the problem. The opening consensus, 'agreed by all parties' (para 2), the buyers ('persons of quality and fortune', para 10), and 'those politicians who dislike my overture' (para 32) are all shown to be the parties who frame the poor as a burden. (3) Complicity of rulers and observers. Landlords 'have already devoured most of the parents' (para 12). England 'would be glad to eat up our whole nation' (para 31). The readership's own 'we' and 'our' are indicted in para 29: 'our women', 'our shopkeepers', 'sell our country and consciences for nothing'. (4) The frame the persona refuses. The 'other expedients' list (para 29) names the excluded frame and gives the exclusion rule openly: 'let no man talk to me of these and the like expedients' (para 30). (5) The speaker's position. The disinterest clause (para 33) and the proposer's self-description as 'wearied out ... with offering vain, idle, visionary thoughts' (para 31) ironise the neutral projector, who is exempt from his own scheme. (6) The victims' standpoint. It is invoked ('first ask the parents of these mortals', para 32), but the persona supplies the answer. Why explicit rather than implicit: paras 12, 29, 30 and 31 contain lines whose critical target is readable without reconstruction. Limits: the text never speaks in the author's own voice, never audits its own sectarian, gendered or class framing, and never lets the poor speak.
>
> - “devoured most of the parents, seem to have the best title”
> - “not to sell our country and consciences for nothing”
> - “let no man talk to me of these and the like expedients”
> - “which would be glad to eat up our whole nation without it”
> - “first ask the parents of these mortals”
> - “I have not the least personal interest”
> - “giving some pleasure to the rich”
> - “as a little bordering upon cruelty”

- **本阶结论**：Text level: order 4 is explicit and staged through irony. The work makes its persona's objective visible: usefulness to a 'publick' that means 'persons of quality' and 'giving some pleasure to the rich' (paras 10, 33). It also shows who defines the problem ('all parties', 'politicians', para 2 and para 32), and it implicates landlords, England and the readership's own 'we' (paras 12, 29, 31). Its reflexivity stops short of itself. The counter-agenda in para 29 speaks from the standpoint of the Protestant political nation. It assigns blame to 'our women', town girls and shopkeepers without audit. It names the Catholic majority 'our most dangerous enemies' and the poor 'our savages' and 'creatures in humane figure' (paras 10, 21, 32), with no frame-break of comparable clarity. The poor never speak. Method level: the round-2 audit confirms that all six round-1 directives were implemented in orders 0–3, with consistent paragraph indexing and verified quotes. No new substantive problems were introduced. The remaining issues are minor and already disclosed in caveats or extensions, so the analysis is declared converged. The main residual bias of the analysis as a whole is that it inherits the implied author's para 29 objective as its leverage frame. Order 4 records this here and does not push it back down.

##### 文本在本阶的运作强度

- **得分**：0.75
- **说明**：Reflexive critique of the goal, of problem definition and of observer complicity is the work's main operation. Paras 12, 29, 30 and 31 make it readable without heavy reconstruction. The score is held below 0.85 for three reasons: the reflexivity depends on irony and a persona, it never turns on the work's own sectarian and gendered frame, and it speaks for the poor rather than letting them define the goal. This matches the order-0 profile (显性, 0.75).

##### 原文证据

| 引文 | 位置 | 支撑 |
|---|---|---|
| I think it is agreed by all parties | para 2 | Problem definition is shown as an elite consensus that frames the children, rather than extraction, as the grievance. |
| giving some pleasure to the rich | para 33 | The persona's own list of beneficiaries exposes whose 'publick good' is being optimised. |
| devoured most of the parents, seem to have the best title to the children | para 12 | Frame-break: the scheme only makes literal the landlords' existing extraction, which implicates the problem's 'solvers'. |
| which would be glad to eat up our whole nation without it | para 31 | England is implicated as a consuming power, by allusion. |
| whereby we can incur no danger in disobliging England | para 31 | The feasibility constraint is named openly, which makes the excluded political frame visible. |
| Of curing the expensiveness of pride, vanity, idleness, and gaming in our women | para 29 | The readership's 'our' is indicted. This is also a gendered allocation of blame that the text does not audit. |
| not to sell our country and consciences for nothing | para 29 | Self-indictment of the Irish political nation, i.e. of the observers and readers themselves. |
| Of teaching landlords to have at least one degree of mercy towards their tenants | para 29 | The suppressed real agenda names the landlords' will as the variable. |
| let no man talk to me of these and the like expedients | para 30 | The rule of frame exclusion is stated openly, so the reader sees what is being kept off the table. |
| I calculate my remedy for this one individual Kingdom of Ireland | para 29 | Scale is fixed explicitly: the persona confines the frame to Ireland, which signals that the problem is relational and political. |
| first ask the parents of these mortals | para 32 | The victims' standpoint is invoked, but the persona supplies the answer, so the poor never define the goal. |
| There being a round million of creatures in humane figure | para 32 | Dehumanising description of the poor, left without counter-signal: a reflexive blind spot. |
| a circumstance not much regarded by our savages | para 10 | 'Our savages' places the poor outside the speaking 'we'. The text does not audit this term. |
| the principal breeders of the nation, as well as our most dangerous enemies | para 21 | The sectarian frame toward the Catholic majority, with no clear ironic reversal at this point. |
| I have not the least personal interest | para 33 | The observer's claimed neutrality is ironised: exemption from the cost is what makes proposing it possible. |
| wearied out for many years with offering vain, idle, visionary thoughts | para 31 | The proposer, and so the genre of the pamphlet itself, is placed under irony as a speaker position. |
| as a little bordering upon cruelty | para 17 | A selectively applied moral objection exposes how the projector frame pushes ethics to the margins. |

##### 缺口与盲区

- The critique is never stated in the author's own voice. Para 29 comes closest, but it is still uttered by the persona as a list to be dismissed.
- The work does not audit its own sectarian frame. Catholics appear as 'our most dangerous enemies' (para 21) and as a group whose reduction is an 'advantage' (paras 13, 21), and the text offers no frame-break as clear as para 12's.
- The work does not audit its gendered allocation of blame: 'our women' (para 29), penniless town girls (para 18), mothers as 'breeders' and as murderers of 'bastard children' (paras 5, 6, 10).
- The poor, mothers, children and Catholics never speak. The only appeal to them (para 32) is answered for them.
- No positive goal is stated beyond the negated list in para 29. The text does not say what a just objective would be, or who should set it.
- The England–Ireland relation is excluded by fiat ('no danger in disobliging England', para 31) and is only alluded to, never analysed.
- The text does not consider how its own form might act on readers, for example the risk of being read literally, or whether shaming produces 'hearty and sincere attempt'.

- **修订说明**：Round 2. Every round-1 directive was checked against the current orders 0–3. (1) Order 3 major (constraint-fixing replaces misattribution): implemented across summary, text_self_revision, update rule 2, learning_risks '其他' and the extensions. It is consistent with para 30 and order 1's A2. (2) Order 1 major (two-part P15 and A10, gendered and class blame noted): implemented. The verdict and the tests cover both parts. (3) Order 0 minor (thesis and subject_domain include para 29; o4 rationale reworded; 33-paragraph index): implemented. The index was independently re-counted at 33 paragraphs and matches. (4) Order 1 minor (dish slippage removed, Psalmanazar moved to extensions, A10 soundness 0.55 and conditional): implemented. (5) Order 2 minor (re-citation, England moved to extensions, ImplWill split and exogenous, HeirMis respecified, dissenters noted): implemented. All loop polarities re-checked as correct (L2 and L3 reinforcing; L4–L7 balancing). (6) Order 3 minor ('ask the parents' as rhetorical, re-citation): implemented. Spot-checked quotes in orders 0–3 are verbatim. No new substantive errors were found. Residual minor points (listed in analysis_audit) are already disclosed and do not justify another revision loop. This order-4 version adds, on the text side, the unaudited 'our savages', 'creatures in humane figure' and 'most dangerous enemies' frame, and on the method side, the analysis's inheritance of the para 29 objective. Converged.
- **文本自身的反身内容**：The work makes the persona's objective, its definers and its beneficiaries into variables. The goal of usefulness to 'the publick' is followed to cannibalism, and its beneficiaries are named as 'persons of quality' and 'the rich' (paras 10, 33). The problem-definers ('all parties', 'politicians', 'wise men', paras 2, 32) are shown to share the premise. Landlords and England are cast as the real consumers (paras 12, 31). The readership's own 'we' is indicted: foreign luxury, faction, selling 'our country and consciences', no mercy to tenants, dishonest dealing (para 29). The persona's claim of neutrality is undercut by his exemption (para 33), and the proposer's genre is ironised (para 31). The text also names its own exclusion rules openly ('let no man talk to me of', para 30; 'no danger in disobliging England', para 31), so the excluded frame stays visible. What the text does not reflect on: the boundary of its speaking 'we', which describes the poor as 'our savages' (para 10) and 'creatures in humane figure' (para 32) and Catholics as 'our most dangerous enemies' (para 21); its gendered blame (paras 5, 18, 29); and its own act of speaking for the poor (para 32). Its reflexivity is real but stops at its own standpoint.
- **隐含目标**：Persona level, locatable in the text: maximise net usefulness of the poor to 'the publick'. That means making children 'sound and useful members of the commonwealth' by a 'fair, cheap and easy method' (para 2), measured as an increase in the 'nation's stock' (para 23). It operates under the constraints 'no expence and little trouble, full in our own power' and 'no danger in disobliging England' (para 31). Its beneficiaries are 'advancing our trade, providing for infants, relieving the poor, and giving some pleasure to the rich' (para 33). Work level, locatable through para 29 and para 30: the counter-objective implied by the 'other expedients'. It amounts to the economic and moral self-reliance of the Irish political nation: native manufacture, no foreign luxury, parsimony, patriotism, ending faction, landlord mercy, honest dealing. Its binding variable is a 'hearty and sincere attempt' by those with power (para 30). Analysis level: orders 0–3 judge the persona by validity and soundness. They then adopt the work's para 29 objective, reducing extraction and raising Work and Money, as their leverage frame (order 2 leverage points; the order 3 pilot extension).
- **目标批判**：The persona's objective counts persons by net yield to a 'publick' that excludes the persons being counted. It is chosen by the projector class and its customers, and its legitimacy rests on 'computation', hearsay authority and claimed disinterest. The work demolishes it by reductio. The work's own counter-objective is narrower than its critique suggests. First, it is still aggregate and national: 'love our country', money circulating 'among our selves' (paras 23, 29). The welfare and voice of the poor appear only as objects of 'mercy' and 'relieving'. Second, it is set from the standpoint of a 'we' that excludes the Catholic majority ('our most dangerous enemies', para 21) and treats the poor as 'our savages' (para 10). Third, it distributes responsibility partly onto women's 'vanity' and 'gaming', penniless girls and shopkeepers (paras 18, 29) without evidence. Order 1 already found this asymmetry. Fourth, by declaring remedies must incur 'no danger in disobliging England' (para 31) it keeps the political relation off the table, though ironically. The analysis inherits the second-level objective as its default. That bias is acceptable only because the lower orders label it as text-derived and keep design proposals in their extensions.

##### 替代目标

| 目标 | 受益/受损者 | 向下改写 |
|---|---|---|
| Survival, health and dignity of poor children and families as ends in themselves: reduce the 'perpetual scene of misfortunes' named in para 32 (want of sustenance, house, clothes), rather than reduce the 'burden' they impose. | Benefits poor mothers, children, labourers and the aged. Costs fall on landlords and the propertied, who would bear transfers or rent relief. | Order 1: P14 is rejected from the outset, and the persona's chain becomes inadmissible rather than merely unsound. The evaluation shifts to whether the para 29 remedies improve welfare, not national stock. Order 2: the target variables become Misery, Deaths and KidExodus, and the PoorPop 'incumbrance' framing drops out. The L5 death loop is read as system failure, not equilibrium. Order 3: signals move from merchants' prices to mortality, begging and destitution counts, and success criteria are set from the affected population's condition. |
| Reduce landlord and absentee extraction: 'taxing our absentees', landlord 'mercy towards their tenants', an end to distraint stripping tenants bare (paras 12, 22, 29, 32). | Benefits tenants and cottagers. Costs fall on landlords, absentees and the rent-dependent gentry, who make up much of the readership. | Order 1: P15(a) becomes the central claim, and the burden of evidence (rents, remittances) becomes the key test. P15(b)'s blame on women and consumers recedes. Order 2: RentTake is the dominant leverage point, and the L4 extraction ceiling is the thing to break. Order 3: the learning target is landlords' will (ImplWill), which the text treats as fixed. Double-loop learning becomes the main design problem. |
| Economic self-reliance of the Irish political nation: native manufacture, rejection of foreign luxury, honest trade, end of faction (paras 23, 29). This is the work's own implied counter-objective. | Benefits Irish producers, the Protestant gentry and the domestic money stock. Costs and blame fall on importers, shopkeepers, women consumers and, implicitly, English interests. | Order 1: P15(b) gains weight, and its unevidenced gendered charges need testing. Order 2: ForLux, Money, BuyIrish and the L7 collusion loop become central. Order 3: the buy-native pilot with shopkeeper inspection becomes the core experiment. This is close to the analysis's current default. |
| Political voice of those defined as the problem: let poor tenants and the Catholic majority, rather than 'all parties', 'persons of quality' or 'politicians', define the goal (the text's para 32 appeal, taken seriously). | Benefits Catholics, tenants, mothers and labourers. Costs fall on the definitional monopoly of the Protestant political nation, including the satirist's own standpoint. | Order 1: A7's anti-Papist 'advantage' and the para 21 framing are tested as possibly the work's own premises, not only the persona's. Order 2: PapShare is no longer a problem variable, and the Tithes and ProtExit chain is reframed. Order 3: the poor become signal sources and decision-makers, which reverses the data bias of elite hearsay. The para 29 agenda itself becomes subject to revision by the affected population. |
| Move the will of those in power: produce a 'hearty and sincere attempt' (para 30) rather than design further schemes. | Benefits everyone harmed by non-implementation. Costs fall on the reputation and convenience of the inactive elites. | Order 1: the satire is evaluated as persuasion, by whether it works on readers, rather than as proof. Order 2: ImplWill becomes endogenous, with feedback from public shame and pressure, and the despair chain could close as a loop. Order 3: learning aims at signals and levers on will, as in the order-3 extension on will itself. |

##### 利益相关者

| 群体 | 声音 | 利益与视角 |
|---|---|---|
| The projector persona | 主导 | To be credited as a 'preserver of the nation' (para 2) for a 'cheap and easy' scheme that offends no powerful party. He claims disinterest (para 33). |
| Implied author (Swift) behind the irony | 存在 | To shame landlords, England and the Irish political nation into attempting real remedies (paras 12, 29–31). He is audible only through irony and frame-breaks. |
| Landlords, squires, 'persons of quality and fortune' | 存在 | Addressed as customers and as the beneficiaries of rent and distraint (paras 10, 12, 14, 22). They are implicated as the actual 'devourers'. |
| Absentee landlords | 微弱 | Their rents leave the country. They appear only in 'taxing our absentees' (para 29). |
| England | 微弱 | Its dominance is taken for granted ('no danger in disobliging England') and alluded to as a would-be consumer of 'our whole nation' (para 31). |
| Poor mothers ('breeders') | 缺席 | Survival and support for their children. They are depicted extensively (paras 1, 5, 6, 10, 14, 26) and never voiced. In para 32 the parents' preference is supplied for them. |
| Infants and children | 缺席 | Life itself. They are the object of every computation and have no standpoint in the text. |
| Catholic majority ('Papists') | 缺席 | Spoken of as 'our most dangerous enemies' and Jacobite plotters (paras 13, 21). They are never addressed as part of the 'we'. |
| Dissenting Protestant emigrants | 微弱 | Freedom from paying tithes 'to an episcopal curate'. They are described sympathetically as 'good Protestants' (para 21). |
| Aged, diseased, maimed poor and unemployed young labourers | 缺席 | Subsistence and work. The persona treats them as an 'incumbrance' dying 'as fast as can be reasonably expected' (para 19). |
| Women of the town and gentry women | 微弱 | They are accused of 'pride, vanity, idleness, and gaming' and unpaid 'foreign fineries' (paras 18, 29). They are blamed but never heard. |
| Merchants and shopkeepers | 微弱 | Merchants serve as price informants (para 7). Shopkeepers are accused of collusive cheating (para 29). |
| Politicians, rival projectors, 'wise men' | 存在 | Holders of policy authority, addressed and challenged (paras 4, 32). Their 'computation' is mocked. |
| Readers (the 'we' and 'our' of the political nation) | 存在 | Addressed as fellow members of 'the publick' and then indicted for selling 'our country and consciences' (para 29). |
| Informants (the American, the Cavan gentleman, the 'grave author', Psalmanaazor) | 存在 | They supply the elite and foreign hearsay on which the scheme rests (paras 6, 9, 13, 17, 18). |

- **定义权**：In the text the problem is defined by consensus among the propertied: 'agreed by all parties' that the children are a 'grievance' (para 2). The goal is set by the projector in the name of 'the publick' (title, para 33). The scheme is to be judged by 'politicians' and 'wise men' (para 32) and paid for by 'persons of quality' (para 10). The persona's claim to legitimacy rests on 'computation' (para 4), testimony from 'merchants', 'a very knowing American' and a 'grave author' (paras 7, 9, 13), and personal disinterest (para 33). The work exposes each of these as hollow. The satirist, however, also keeps the power to define. He decides which remedies are real (para 29) and whose vices count (women, shopkeepers, factions). The poor's definition is presupposed, not sought (para 32), so it never enters. Neither the persona nor the implied author grants definitional power to mothers, tenants or Catholics. The legitimacy the work implicitly claims is moral: the reader's recoil at the conclusion and recognition of the frame-breaks. That legitimacy is real, but it is exercised from within the speaking 'we' that the text never audits.

##### 观察者效应

- Naming as commodification. The persona's vocabulary ('breeders', 'dam', 'carcass', 'saleable commodity', paras 4, 6, 7, 14) performs the act it describes. Describing the poor as stock is already the landlords' practice put into words, and the satire makes this performativity visible.
- Consensus manufactures the problem. 'Agreed by all parties' (para 2) turns the presence of children, rather than extraction, into the agreed 'grievance'. The way the problem is observed fixes the space of solutions that follow.
- Ventriloquism. 'First ask the parents ... whether they would not ... think it a great happiness' (para 32). The observer constitutes the victims' preference by answering for them. The text dramatises this, and the analysis notes that the poor are thereby kept silent.
- The neutral observer as interested party. The disinterest clause (para 33) shows that the observer's exemption from the cost is the condition for proposing it. Observer position shapes what can be proposed.
- Designed effect on readers. The pamphlet is offered 'to publick consideration' (para 10) and dares 'those politicians who dislike my overture' to 'attempt an answer' (para 32). It is built to provoke a reaction in its observers. Whether it achieves that is not addressed in the text.
- Analysis-level effect. Orders 0–3 read from the position of a reader who recognises the irony and shares the para 29 agenda. The order-2 reconstruction gives the text more systemic coherence than it states (disclosed in text_model_vs_reconstruction). The framework's reward for irony may also inflate the order-4 score (see analyst_extensions).

##### 框架盲区

- The speaking 'we' excludes the poor majority. They appear as 'our savages' (para 10), 'creatures in humane figure' (para 32) and 'Papists ... our most dangerous enemies' (para 21), never as co-definers of the goal.
- Gendered responsibility. Women carry blame as 'breeders', as murderers of 'bastard children', as vain gamblers and as penniless show-offs (paras 5, 6, 10, 18, 29). Husbands' beating of pregnant wives is noted only through a livestock analogy (para 26).
- The political scale is closed off. The remedy is confined to 'this one individual Kingdom of Ireland' (para 29) and must incur 'no danger in disobliging England' (para 31). The England–Ireland relation is the frame the persona refuses, and the work only gestures at it.
- The value vocabulary of the counter-agenda is moral and economic (parsimony, patriotism, mercy, honesty, para 29). It contains no language of rights, tenure or political participation for the poor.
- A charity frame. 'Relieving the poor' and 'alms' (paras 1, 33) cast the poor as recipients rather than claimants.
- Time. Misery is projected 'for ever' (para 32), while reform is given no horizon beyond the open gate of a 'glympse of hope' (para 30).

##### 对本分析的自我审计

| 阶次 | 问题 |
|---|---|
| 0 | The round-1 directives are implemented: thesis and subject_domain include para 29, the o4 wording is corrected, and the 33-paragraph index is re-counted and correct. Residual and acceptable: the thesis presents the para 29 list, including its misogynist items, as the author's agenda. The caveats already mark that sincere reform and persona contempt are hard to separate. No action needed. |
| 1 | The two-part P15 and A10 are implemented, A10 soundness is 0.55 and conditional, the dish slippage is removed, and Psalmanazar is moved to the extensions. Residual minor points. (a) P15(b) gives para 18 (penniless town girls, inside the persona's Psalmanazar digression) the same evidential standing as the para 29 list, although para 18 is more embedded in persona voice. A10's hidden assumptions already flag this as 'not settled by the text'. (b) Numerical validity and soundness scores carry an appearance of precision. (c) The dehumanising terms 'our savages' (para 10) and 'creatures in humane figure' (para 32) are not in the terms list. Order 4 records them as blind spots. None of these warrants another loop. |
| 2 | Re-citation, England moved to the extensions, ImplWill made exogenous, HeirMis respecified and the dissenter wording are all implemented. Loop polarities are verified. Residual minor points: Money→TenAssets cites para 32, which strictly concerns paying rent rather than holding assets. Misery→TenAssets is an analyst closure listed among causal links, though its note labels it as such. The leverage points adopt the para 29 objective, but they are text-located, and order 4 records the inheritance. |
| 3 | The constraint-fixing rewrite, the fidelity-check reframe, 'ask the parents' as a rhetorical device and re-citation are all implemented. The rewrite is consistent with para 30 and order 1's A2. Residual minor point: the label 'single-loop learning' in learning_risks is an analyst classification term outside analyst_extensions. Its content is anchored in para 31 and Argyris is credited only in the extensions, so it is acceptable. |
| 0 | Strict-order check across orders 0–3. The presence judgements (o1 显性 0.75, o2 隐性 0.4, o3 隐性 0.25, o4 显性 0.75) are each backed by verbatim quotes, and no absent order was mis-rated. External knowledge (Psalmanazar as impostor, Rabelais, Penal Laws, Woollen Act, Swift's earlier pamphlets) consistently sits in analyst_extensions. No projection into text fields was found. |

##### 修订指令

_（无）_

- **已收敛**：是

##### 开放问题

- Is the para 29 list, including 'pride, vanity, idleness, and gaming in our women', Swift's sincere agenda, the persona's colouring, or both? And does the answer change whom the satire indicts?
- Can a satirist speak for the poor ('first ask the parents', para 32) without repeating their silencing? Who in 1729 Ireland had the legitimacy to define the problem?
- Does a satire that depends on the reader recognising the irony move the will of those in power ('hearty and sincere attempt', para 30), or does it let readers feel absolved by recoiling?
- Is the sectarian framing of Catholics as 'our most dangerous enemies' (para 21) part of the refuted premise set or part of the author's own 'we'? How should modern readers weigh that against the work's anti-commodification force?
- How far does the reductio against valuing people as 'stock' apply to present-day cost-benefit practice and 'burden' framings of the poor and the aged, and who should decide where the analogy breaks?


### 分析者延伸（非原文内容，与上文严格分开）

| 要点 | 判定依据 |
|---|---|
| The para 29 'we' (our women, our shopkeepers, love of our country) is plausibly the Protestant political nation of 1729 Ireland, from which the Catholic majority was legally excluded under the Penal Laws. If so, the work's counter-objective of national self-reliance is defined by a minority that speaks of the majority as 'Papists' and 'savages'. The reflexive audit therefore covers rulers but not the boundary of the speaking 'we'. | External historical knowledge (Penal Laws), combined with paras 10, 21 and 29. |
| Genre reflexivity: the work is itself a 'proposal', so it satirises its own genre. Biographically, Swift had promoted several para 29 items (Irish manufacture, 1720; the Drapier's Letters, 1724–25). The 'wearied out' proposer (para 31) can be read as authorial self-irony. The text does not say this. | External biography; already recorded in the order-1 and order-3 extensions. |
| Self-audit of the method: the five-order framework scores ironic self-undermining texts high on reflexivity. That may systematically favour satire over sincere texts that state their limits plainly. This analysis also reproduces the text's silence about the poor, because every 'voice' it cites is Swift's or the persona's. No source in the analysis comes from the affected population. | Analyst self-audit of orders 0–4. |
| Present-day relevance: the reductio targets valuing persons by net yield to an aggregate. That still bears on cost-benefit practice, for example the value of a statistical life and economic-burden framings of the poor or the aged. Para 19's 'happily delivered' anticipates rhetoric of 'burden relief' in welfare debates. Applying the satire this way is the reader's extension, not the text's claim. | Analyst extrapolation from paras 7, 19 and 23. |
| Order-4 presence is a judgement call. Because all critique is voiced through a persona, a stricter reading could rate it 隐性. The analysis keeps 显性 because paras 12, 29–31 name targets whose critical sense survives without reconstruction. A reader who misses the irony would see only order 1, as order 0 already caveats. | Analyst reasoning on the presence criteria. |


_本阶共 2 个版本，以上为最终版。_


## 反身迭代历史


### 第 1 轮审计

- 重跑阶次：0、1、2、3

| 目标阶次 | 指令 | 理由 | 严重度 |
|---|---|---|---|
| 3 | Rewrite the 'wrong lesson' diagnosis throughout: summary, text_self_revision, update_rules (the second rule's 'method'), learning_risks entry '其他', and the error-attribution analyst extension. Replace it with this: the persona correctly locates failure in the absence of a 'hearty and sincere attempt' (para 30). His update is to give up on changing elite will and to select only options 'full in our own power' that incur 'no danger in disobliging England' (para 31). The learning failure is fixing the power structure as an unrevisable parameter. Classify the risk as constraint-fixing or single-loop learning, not misattribution. Keep the fidelity-check extension, but reframe it as separating 'not attempted' from 'failed' for readers, not as correcting the persona. | The current reading contradicts para 30 and order 1's A2, and it puts the satirical point in the wrong place. The text blames will, not content. | major |
| 1 | Revise P15 and A10 so the work's implied indictment has two parts: (a) landlords and England devour the poor (paras 12, 31, 32); (b) the Irish political nation and readership are complicit through 'foreign luxury', women's 'pride, vanity, idleness, and gaming', 'animosities and factions', selling 'country and consciences for nothing', and dishonest shopkeepers (para 29), plus the 'plump young girls' in 'foreign fineries' (para 18). Add (b) to A10's premises, and note in the verdict that part (b) shifts blame in gendered and class-specific ways, which order 4 identifies as unaudited. | P15 is the work's main thesis and is explicitly anchored in the para 29 list. As written it leaves out about half of that list and misrepresents whom the reductio targets. | major |
| 0 | Update thesis and subject_domain to include the self-indictment of the Irish ruling class and consumers (para 29). In order_profile.o4.rationale, change 'moves the right to judge onto the victims' to 'invokes the victims' standpoint, with the persona supplying their presupposed answer; the poor never speak'. Re-index structure_outline using para 1 = 'It is a melancholy object' (33 paragraphs). | Keeps the routing profile consistent with the text and with the corrected order-1 thesis, and gives all orders one evidence index. | minor |
| 1 | Delete the 'two dishes ... four dishes' slippage from adler_critiques.illogical and from A4's assessment (para 10's quarter-per-dish logic makes 'four dishes' consistent). Move the Psalmanazar-impostor point from adler_critiques.uninformed to analyst_extensions. Either lower P15's soundness score or state explicitly that it is conditional on external evidence of extraction. | Removes an analyst misreading, enforces the separation of text from external knowledge, and corrects the asymmetric scrutiny. | minor |
| 2 | (1) Re-cite every paragraph using the 33-paragraph index (trap = para 19; distraint = para 22; tithes = para 21; glut = para 13; shopkeepers = para 29; intergenerational chain = para 32; despair = para 31). (2) Mark EngCurb → Work and R11 as analyst extension or downgrade them to a weak allusion. (3) In L8, separate ProposerDespair from ImplementerWill (landlords, shopkeepers, rulers), and note that the text treats the latter as exogenous. (4) Rename or re-specify Misery → PoorKids as transmission of the condition, not growth in numbers. (5) Optionally note that the tithe-emigrants are non-episcopal Protestants by the wording of para 21. | Fixes the citation trail, moves an external-history link out of the textual model, and corrects two places where agency or variables are mis-specified. | minor |
| 3 | Recast the 'ask the parents' experiment as a rhetorical device with a presupposed answer (para 32), not a data source. Re-cite paragraphs using the 33-paragraph index (refinement = para 17; strategy switch = para 31; replacement criterion = para 32). | Avoids presenting the text as giving victims voice, and keeps citations consistent. | minor |


### 第 2 轮审计

- 结束原因：四阶判定已收敛

_（无）_
