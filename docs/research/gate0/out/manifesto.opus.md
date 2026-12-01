# 五阶反身剖析：The Communist Manifesto (Marx and Engels, 1848)

- 来源：粘贴文本（text，72,883 字符）
- 模型：claude_cli
- 状态：done　反身审计轮数：2

> **阶次结构判定**：Order two (generative mechanism) is explicit and dominant. Order four (ideology critique) is explicit but asymmetric, critical of opponents and validating of itself. Order one (propositional proof) is explicit but polemical and empirically unverified. Order three (learning and revision) is implicit, thin, and limited to actor-level and tactical rules.

## 综合

- **总览**：The Communist Manifesto (1848; 1888 English edition) is a hybrid text. It combines a theory of history and political economy (Section I and part of Section II) with a party programme, a polemic against rival socialisms, and a performative call to action (the 10 points, Sections III–IV, the closing appeal). Its strongest work is at order two. It builds a generative model of bourgeois society: reinforcing loops of market, industry and capital; a crisis 'fix that fails'; polarisation; and the 'grave-digger' loop, in which capital produces and arms the class that will expropriate it. Order four is also explicit. The text runs a sustained ideology critique over who defines 'freedom', 'individual', 'culture' and 'eternal truths', and it sorts every rival socialism by its authors' class standpoint. That reflexivity is asymmetric: the text accepts that its own ideas are class-conditioned but treats this as a guarantee of truth, and it never opens its goal or its 'inevitable' outcome to revision. Order one is explicit but polemical. It gives sharp definitions and well-built rebuttals, but its load-bearing empirical premises (wages tend to subsistence, pauperism outpaces wealth, the middle strata disappear, the proletariat is an 'immense majority') are never tested. Order three is only implicit and thin. Actors learn and adapt: workers' organisation regroups 'stronger', transitional measures vary by country, alliances depend on conduct. The theory itself has no error signal, failure condition or update rule. The central finding across orders is that the necessity claims rest on none of the orders where they appear. Order one's derivations overreach. Order two's own model makes the outcome depend on which loops dominate, including a conscious party-agency loop. The thinness of order three removes any way to detect failure. Order four shows that 'inevitability' works as a fixed, mobilising goal rather than a revisable conclusion.
- **阶次结构判定**：Order two (generative mechanism) is explicit and dominant. Order four (ideology critique) is explicit but asymmetric, critical of opponents and validating of itself. Order one (propositional proof) is explicit but polemical and empirically unverified. Order three (learning and revision) is implicit, thin, and limited to actor-level and tactical rules.

##### 五阶矩阵

| 阶次 | 原文在场判定 | 文本强度 | 关键发现 |
|---|---|---|---|
| 0 | 显性 | 0.85 | Hybrid genre: commentary and polemic (0.3), social science (0.25), history (0.2), policy and programme (0.15), philosophy (0.1). Read this way, a single document both explains history and tries to make it, and that dual nature drives most of the tensions found at higher orders. The 1888 prefaces and Engels's notes are absent from the supplied text, so the authors' later self-revisions cannot count as evidence. |
| 1 | 显性 | 0.50 | The text states universal theses and stipulative definitions, such as capital as 'social power' and political power as 'organised power of one class for oppressing another', and builds well-shaped rebuttals: the dilemma on self-earned property and the nine-tenths argument. Its key derivations overreach, however. 'Equally inevitable' victory contradicts the text's own 'common ruin' alternative. The ideology argument dismisses objections by their origin (genetic fallacy). 'Social' is used equivocally. The laziness reply misses the incentive objection. The empirical premises (P4, P5, P2/P6, P14) are asserted without data, and several are undercut by details the text itself reports: unions keeping up wages, the ten-hours' bill, a peasant majority in France, a petty bourgeoisie that keeps renewing itself. |
| 2 | 显性 | 0.90 | This is the text's core method. Stocks (markets, productive forces, capital, proletariat, middle strata, union) are linked by a cross-epoch 'fetter' rule and by explicit feedback: market–industry–capital reinforcement (L1/L2), crisis oscillation whose remedy enlarges later crises (L3+L4), polarisation (L5), a ratchet of association against competition (L6), the grave-digger balancing loop (L7), and an explicit party-agency loop (L12: Union → Defection → Party → Union). The text's own components also contain counter-loops (wage-keeping and reform, L8), a 'common ruin' attractor, and agency of variable strength. In the text's own model the outcome is therefore loop-dependent, yet the text presents it as necessary. |
| 3 | 隐性 | 0.20 | The learning in the text belongs to actors and to tactical rules, not to the theory. Workers' organisation regroups 'stronger' and comes to measure success by union rather than immediate results. Strategic targets move from machines to the class and political struggle. Transitional measures 'appear insufficient' and then 'outstrip themselves', and they vary by country. Alliance rules depend on whether the bourgeoisie 'acts in a revolutionary way'. Section III condemns rivals for failing to update (disciples 'hold fast', ideas transplanted without their conditions) but never applies that test to itself. No prediction carries an error metric or failure condition, and experiments are explicitly rejected. |
| 4 | 显性 | 0.60 | The text explicitly contests definitional power. It takes the definition of Communism away from the 'Powers', of freedom and individuality away from the bourgeoisie, and of socialism away from the rival socialists. It also knows it is a performative intervention ('instil... the clearest possible recognition'). The reflexivity is asymmetric. Class-conditioning discredits the opponents' ideas but validates the authors' ideas, and no criterion separates the two cases. The goal has three tiers (conquest of power, then maximal growth of productive forces, then the 'free development of each'). It rests on three grounds of legitimacy that can conflict (epistemic vanguard, historical necessity, majority), and it is never itself historicised. |

##### 跨阶洞见

| 洞见 | 涉及阶次 |
|---|---|
| 'Inevitability' is supported by none of the orders where it appears. At order one it is a derivation that contradicts the text's own disjunction ('common ruin'). At order two the text's model makes the revolutionary threshold depend on how fast Union grows, and that partly depends on the conscious agency loop L12. At order three there is no failure condition, so an unrealised forecast can always be read as 'not yet'. Only at order four does its function become clear: it is a fixed, mobilising goal written into a performative act. Necessity is better read as a rhetorical and goal-setting device than as a result of proof or mechanism. | 1、2、3、4 |
| The asymmetric reflexivity at order four explains why order three is thin. The text places its own conclusions as 'merely express[ing] actual relations' and credits the party with knowing 'the ultimate general results', so the theory is privileged by its conditioning rather than exempted from it. A theory that treats its origin as a warrant of truth has no motive to build error signals. The learning criteria the text uses on rivals in Section III (keeping pace with conditions, not 'holding fast' to the masters, not transplanting ideas without their conditions) are therefore a revision meta-rule that already exists in the text and is turned only outward. | 3、4 |
| The same pieces of the text's own evidence (unions 'keep up the rate of wages', the ten-hours' bill, crisis relief through new markets, a petty bourgeoisie 'ever renewing itself') change status at each order. At order one they are unintegrated anomalies that undercut P4, P5 and P2. At order two they form a balancing loop (L8) that could dominate. At order three they are signals the text records but never uses to update. At order four they define a competing objective (material security through reform) that the text names 'bourgeois Socialism' and rejects. Whether these facts count as noise, counter-loop, unused signal, or alternative goal depends on the order of analysis. | 1、2、3、4 |
| The text contains two theories of ideas. At order two, R14 says ideas follow material conditions ('ruling ideas... of its ruling class'), while R19–R21 make party theory and agitation a causal input to Union. Order four shows this is not a slip. The Manifesto is the agency channel it describes, an intervention that produces the class consciousness it then cites as maturing. This has a consequence for order one: later history that tests the text (e.g. T5) was partly shaped by the text, so the claims are not cleanly testable. | 1、2、4 |
| The withering away of political power is secured by definition, not by mechanism. At order one, 'political power is merely class power' makes P13 analytically true. At order two this becomes the self-liquidating loop L11, set against the runaway inroads loop L10, with no stock for the interests of those holding centralised power. At order four, future administrators of the transitional State appear as an absent stakeholder, and the party appears only as a carrier of proletarian interests ('no interests separate and apart'). The blind spot in the definition, in the model, and in the list of stakeholders is one and the same. | 1、2、4 |
| The text is open where it acts and closed where it theorises. Order three finds that tactical rules (alliances, country-specific measures, escalation) are revisable, while the theory, the forecasts and the goal are fixed. Order four finds the same split in the guardrails: always bring the property question 'to the front', always instil antagonism. Openness is allowed only inside a frame that is never itself revisable. (External note: the authors' 1872 preface revised the programme and kept the principles, the same pattern, but that preface is outside the supplied text.) | 3、4 |
| The goal has a Goodhart structure that only becomes visible across orders. The only operational target in the transition is to 'increase the total of productive forces as rapidly as possible' (orders two and three). The final end, 'free development of each', is never defined at order one, has no state variable at order two, has no metric at order three, and is not opened for contest at order four. A movement steering by the measurable means has no internal check that it is approaching the end. | 1、2、3、4 |
| The genre judgment at order zero bounds the evaluation at orders one and three. The analysis judged the text mainly by empirical testability and error-correction, which suits a social-science reading. As a manifesto, though, the text is an act of self-definition and mobilisation. Order four correctly treats the testability standard as the analyst's chosen objective rather than a neutral one. The low scores at orders one and three are accurate for the social-science component but do not cover the whole text. | 0、1、3、4 |

##### 阶间张力

- Order one against order two: the text's opening disjunction ('revolutionary re-constitution' or 'common ruin') and its own order-two components (counter-loops, an agency loop of variable strength) make the outcome contingent. Order one's conclusion ('equally inevitable') turns it into a necessity.
- Order two internal (R14 against R19–R21): ideas are stated to follow material conditions, yet party theory and agitation are stated to drive Union. No rule reconciles the two, and the inevitability claim relies on the first while the strategy relies on the second.
- Order three against order four: the text values responsiveness to changing conditions and condemns rivals for 'holding fast'. Its own self-placement as validated by its conditioning blocks the same responsiveness for itself.
- Order one against order four: the genetic argument dismisses opponents' ideas because of their class origin, yet the same genetic standard is applied to the text's own ideas with the opposite sign, and no criterion is given for the difference.
- Order two against order four: the transition centralises credit, transport and production in the State (L10 runaway inroads), while the text asserts a self-liquidating loop (L11). The stakeholder analysis finds no voice or interest assigned to those who would hold that centralised power.
- Order four internal: three grounds of legitimacy (epistemic vanguard, historical necessity, 'immense majority' and 'battle of democracy') conflict wherever the majority is peasant and classed as 'conservative', as the text itself states for France.
- Order three against order four (goal): growth of productive forces as the instrumental metric versus the undefined final end of 'free development of each'. Optimising the means can drift away from the end.
- Order one against order zero: an evaluation built on testability treats as weaknesses what, under the manifesto genre, are features: prophetic confidence, burden-shifting rebuttals, and categories that act as performative labels.

- **迭代演化**：Round 1 of the reflexive audit issued four directives. One was major. Order two had recorded the link from party agency to Union as analyst reconstruction, but the text states it explicitly ('point out and bring to the front the common interests', 'instil... the clearest possible recognition', the property question as 'the leading question', defecting ideologists who 'comprehend theoretically'). Promoting it to a text-explicit variable (Party, PropFocus, R19–R21, loop L12) changed the reading of determinism versus agency. The R14 tension moved from a gap between what the text states and how it reasons, which the analyst had filled, to a contradiction inside the text. That made the order-one inevitability critique internal: the text's own model makes its outcome depend on agency. A weak-agency scenario was added. Three minor directives corrected one characterisation across orders zero, one and three. 'Self-exemption' was replaced by 'asymmetric self-application, validating rather than exempting', because the text does apply materialism to itself and privileges the result. Reading the 'bourgeois ideologists' passage as the authors' self-location was relabelled as analyst inference. At order one, a misreading of the age/sex passage was deleted under charitable reading; critiques relying on outside knowledge were labelled '(external standard)'; the A2 step was softened to an 'unstated bridge'; and test T5 received a caveat that its antecedent is contested. At order three, the learning design stopped quietly assuming growth of productive forces as the loss function. It separated instrumental from final goals and routed the choice of metric to order four. In summary, the claim that the text exempts itself was overturned, the inevitability critique was strengthened, and the text-explicit content at order two grew. Presence levels and scores did not change. In round 2 every directive was verified as implemented and spot-checked quotations were accurate. The only remaining artifact was a cosmetic stray empty key in order two, so the analysis converged. Order four also recorded two limits of the analysis itself: a Popperian testability lens, and reliance on hindsight about history after 1848.

##### 重读问题

| 阶次 | 问题 |
|---|---|
| 0 | Where exactly does the text stop describing and start mobilising? Mark each sentence in Section I as a historical claim, a mechanism, or a summons, and ask whether the genre changes between Section I and Section IV. |
| 1 | Reread the first paragraph of Section I together with the last. Does 'the common ruin of the contending classes' make 'equally inevitable' a contradiction, or is there a charitable reading that reconciles them? |
| 1 | In Section II, which replies answer the objection as stated, and which first redefine it ('freedom' as free trade, 'individual' as the bourgeois, laziness as a 'tautology')? |
| 2 | Trace every passage where the bourgeoisie 'supplies' or 'furnishes' the proletariat with something: weapons, education, communications, defectors. Which of these loops could also run in reverse, stabilising rather than undermining the system? |
| 2 | If ideas only follow material conditions, why does the party need to 'instil' recognition of antagonism? What would the Section I dynamics look like without the party? |
| 3 | Apply Section III's verdicts on rivals (disciples who 'hold fast', ideas transplanted without their conditions, doctrines undone by 'stubborn historical facts') to the Manifesto as read today. Which of its 1847 generalisations would fail its own test? |
| 3 | Which single observation, if any, does the text admit would show its forecast for Germany ('immediately following proletarian revolution') to be wrong? |
| 4 | Who is allowed to define 'the free development of each'? Is there any sentence in the text through which proletarians, women, peasants or colonised peoples could contest the definitions made on their behalf? |
| 4 | The text historicises bourgeois 'eternal truths'. Can its own goal of a classless 'association' survive the same historicisation, and what would that require? |

##### 下一步

- Read the prefaces to the 1872, 1882, 1883, 1888 and 1890 editions, and Engels's 1888 footnote limiting 'all hitherto existing societies' to written history. Code each revision by layer (theory, programme, timing) to test the finding that rules are open and theory is closed.
- Run order-one tests T1–T4 with existing data: the Feinstein and Allen series on British real wages ('Engels' pause'), poor-relief rates, census occupational shares for intermediate strata, and the dating and severity of 19th-century crises.
- Build a minimal simulation of the order-two model (L3/L4 crisis loop with a finite-market cap; L6/L8/L12 governing Union growth; a threshold for revolutionary onset). Map under which parameters each attractor is reached: revolution, reform containment, or common ruin.
- Read contemporary contrast texts: Engels, The Condition of the Working Class in England (1845) for the empirical base; J.S. Mill, Principles of Political Economy (1848) for a rival reading of wages and reform; Proudhon, Philosophie de la Misère, to check how fairly Section III represents him.
- Read later texts that took up the internal tensions the analysis found: Marx, Wage-Labour and Capital and Capital Vol. I (labour-power, the 'moral and historical element'); Lukács and feminist standpoint theory (a criterion for epistemic privilege); Gramsci (agency and ideas); and the Engels 1895 introduction to Class Struggles in France (self-correction on timing).
- For any comparative test of P13 (T5), pre-register coding criteria for 'class distinctions have disappeared' and for 'the political character of public power'. Treat cases after 1917 as contaminated by the text's own performative influence.
- Clean up the analysis artifact: remove the stray empty key in the order-two output and the placeholder field in order four.


## 零阶 · 体裁与定位

> 固定：类别本身（论域 / 属）　｜　开放：无——只做识别与路由
>
> 这是什么文本？它在玩哪一种理性游戏？各阶的权重如何？


- **标题**：The Communist Manifesto (Manifesto of the Communist Party), English edition of 1888
- **作者**：Karl Marx and Friedrich Engels (1888 English edition edited by Friedrich Engels)
- **媒介**：评论/观点
- **Adler 大类**：混合

##### 体裁

| 体裁 | 权重 |
|---|---|
| 评论/观点 | 0.30 |
| 社会科学 | 0.25 |
| 历史 | 0.20 |
| 政策/规划 | 0.15 |
| 哲学 | 0.10 |

- **主题领域**：Political economy and the philosophy of history: class struggle, the dynamics of capitalism ("bourgeois society"), and the program and strategy of a revolutionary workers' party, c. 1847–48
- **核心问题**：Where does modern bourgeois society come from, and why is it bound to collapse? What exactly do the Communists want? And how do they relate to the proletariat, to rival socialisms, and to the other opposition parties of the day?
- **一句话主旨**：All history is the history of class struggles. Bourgeois society built productive forces that its own property relations can no longer contain, and in doing so it created its own grave-digger, the proletariat. That class must win political power, abolish bourgeois private property and with it classes themselves, and set up an association "in which the free development of each is the condition for the free development of all."

##### 结构纲要

| 部分 | 要旨 |
|---|---|
| Preamble ('A spectre is haunting Europe') | Since every European Power already treats Communism as a Power, the party should openly publish its views and aims in a manifesto of its own. |
| I. Bourgeois and Proletarians | The main theory. History is class struggle. The bourgeoisie rose out of feudalism once feudal relations became 'fetters' on new productive forces. It is revolutionary and globalising, but its relations of production now fetter modern productive forces too, which shows up as crises of over-production. The proletariat grows in stages, from Luddite revolt to trade unions to a national class party. The section ends by calling the bourgeoisie's fall 'inevitable'. |
| II. Proletarians and Communists | Explains how Communists relate to the wider workers' movement and sums up the theory as 'Abolition of private property'. Answers bourgeois objections about property, individuality, freedom, family, education, nationality, religion and eternal truths, relying mainly on ideology critique. Closes with a 10-point transitional program and the picture of a classless 'association'. |
| III. Socialist and Communist Literature | Sorts rival socialisms (feudal, clerical, petty-bourgeois, German 'True', conservative/bourgeois, critical-utopian) by the class position behind each one, and rejects each as reactionary, utopian or apologetic. |
| IV. Position of the Communists in relation to the various existing Opposition Parties | Sets out alliance tactics country by country (France, Switzerland, Poland, Germany). Treats Germany as the prelude to a proletarian revolution and makes the property question the leading issue. Ends with an open call for forcible overthrow and the line 'WORKING MEN OF ALL COUNTRIES, UNITE!' |

##### 关键术语

- class struggle
- bourgeoisie
- proletariat
- productive forces
- relations of production / property relations
- fetters
- crises of over-production
- wage-labour and capital
- abolition of bourgeois private property
- ruling ideas / ideology
- political power (as organised class power)
- association (free development of each and all)

##### 五阶画像


###### o1

- **原文在场判定**：显性
- **得分**：0.55
- **理由**：The text states propositions and argues for them. The opening thesis is backed by historical cases (Rome, the Middle Ages). Key terms are defined, e.g. capital as a 'social power' and political power as 'organised power of one class for oppressing another'. Against objections the text runs arguments, such as the reductio and 'tautology' reply to the laziness objection and the 'nine-tenths' argument about property. The argument is rhetorical and polemical rather than formally rigorous. Premises such as 'price of labour = cost of production' are asserted, not tested, and nothing is checked against systematic data.

###### 原文短引

- The history of all hitherto existing societies is the history of class struggles.
- Capital is, therefore, not a personal, it is a social power.
- The whole of this objection is but another expression of the tautology
- private property is already done away with for nine-tenths of the population

###### o2

- **原文在场判定**：显性
- **得分**：0.90
- **理由**：This is the text's main way of working. It sets out a state (productive forces plus relations of production and property), a rule (relations turn into 'fetters' that 'must be burst asunder'), and feedback loops that drive the process. Markets expand, which drives industry, which builds up the bourgeoisie, in a loop. Crises are 'overcome' only by moves that prepare worse crises. Industry creates communications and concentrates workers, which builds proletarian union. The bourgeoisie creates its own grave-diggers, and the proletariat develops through stages. The emergent result, a two-class split and then revolution, is described as generated by these mechanisms rather than designed by anyone.

###### 原文短引

- they became so many fetters. They had to be burst asunder; they were burst asunder.
- by paving the way for more extensive and more destructive crises
- This development has, in its time, reacted on the extension of industry
- What the bourgeoisie, therefore, produces, above all, is its own grave-diggers.

###### o3

- **原文在场判定**：隐性
- **得分**：0.20
- **理由**：The text never discusses revising its own theory against data or error, and presents its conclusions as simply expressing 'actual relations'. Only thin traces of actor-level learning and rule adjustment appear. Proletarian organisation is repeatedly broken by competition and re-forms 'stronger', and the union gained matters more than any single result. The transitional measures depend on context ('different in different countries') and are supposed to 'outstrip themselves' as the movement proceeds. Utopian systems are said to lose value as conditions develop. Rebuilding these traces as order three is the analyst's work and must be labelled as such.

###### 原文短引

- is continually being upset again by the competition between the workers themselves. But it ever rises up again, stronger
- The real fruit of their battles lies, not in the immediate result, but in the ever-expanding union
- These measures will of course be different in different countries.
- bears an inverse relation to historical development

###### o4

- **原文在场判定**：显性
- **得分**：0.60
- **理由**：The text explicitly asks who defines the key concepts and goals: 'freedom', 'individual', 'culture', 'eternal truths'. It argues that ideas and law come out of class position, and that the 'ruling ideas' belong to the ruling class. Section III applies this standpoint analysis to every rival socialism. The text also describes a portion of bourgeois ideologists going over to the proletariat; reading this as the authors' self-location is an analyst inference. The reflexivity is asymmetric. The text applies materialism to its own conclusions ('merely express... actual relations springing from an existing class struggle'), but treats that conditionedness as validating (epistemic privilege), never as a source of possible distortion. The goal (abolition of classes) and the 'inevitable' fall are never opened to revision. The result is strong reflexive critique of opponents and only a privileging, non-critical self-application.

###### 原文短引

- Your very ideas are but the outgrowth of the conditions of your bourgeois production
- by “individual” you mean no other person than the bourgeois
- The ruling ideas of each age have ever been the ideas of its ruling class.
- They merely express, in general terms, actual relations springing from an existing class struggle

##### 主导阶次

- 2
- 4

- **阶次结构判定**：Order two (a generative historical-dialectical mechanism) is explicit and dominant. Order four (ideology critique of who defines concepts and goals) is explicit but asymmetric: the text critiques opponents and applies the same analysis to itself only as validation. Order one (propositional argument) is explicit but rhetorical. Order three (revision of models and rules) is implicit and thin.

##### 分析计划

| 阶次 | 聚焦 |
|---|---|
| 1 | Pin down the core propositions and definitions: the class-struggle thesis, capital as social power, wage = subsistence cost, political power = class power, and the inevitability claim. Rebuild the argument structure of the Section II rebuttals (property, laziness, family, nationality). Mark which premises are asserted without being checked against data. |
| 2 | Map the state–rule–feedback mechanisms in Section I: forces vs. relations ('fetters'); the market–industry–bourgeoisie loop; the crisis loop (destroying productive forces and conquering new markets leads to bigger crises); the proletariat's stages (Luddism, then unions, then party); the bourgeoisie supplying its enemies with weapons and education; and the self-abolishing class rule at the end of Section II. Check where the text turns 'generated' outcomes into 'inevitable' ones. |
| 3 | Original material here is weak. Use only the passages on worker organisation that re-forms after being 'upset', the country-specific transitional measures that 'outstrip themselves', and the claim that utopian systems lose value as conditions develop. Treat these strictly as actor-level learning or adaptation of rules, and keep any rebuilding by the analyst clearly separate. |
| 4 | Cover three bodies of material: the Section II ideology critique (freedom, individuality, culture, law, eternal truths, 'ruling ideas'); Section III's class-standpoint taxonomy of rival socialisms; and the passage on bourgeois ideologists going over to the proletariat, where any reading as the authors' self-location must be flagged as an analyst inference. Then audit the asymmetry. The text applies materialism to its own conclusions ('merely express... actual relations') but treats that as epistemic privilege rather than possible distortion, and it fixes both its goal and the inevitability of the outcome. |

- **分类置信度**：0.85
- **分类说明**：This is a hybrid genre. One part is a theoretical treatise in the philosophy of history and political economy (Section I and part of Section II). The rest is a practical party program and polemic (the 10-point measures, Section IV tactics, the closing appeal). 'Medium' could also reasonably be classed as a party program or policy document. Read as social science, the text makes predictive claims (polarisation, pauperisation, the 'inevitable' fall) without a method for testing them, so the order-one and order-two scores reflect strong mechanism and weak verification. The reflexive critique (order four) is real but asymmetric. It works as a weapon against opponents, and when turned on the text itself it confers epistemic privilege instead of auditing the text. The 1888 edition's prefaces and Engels's notes are not in the supplied text, so any self-revision they contain cannot be counted as evidence.

##### 原文证据

| 引文 | 位置 | 支撑 |
|---|---|---|
| The history of all hitherto existing societies is the history of class struggles. | Section I, opening sentence | Core thesis; order-one propositional claim |
| they became so many fetters. They had to be burst asunder; they were burst asunder. | Section I, paragraph on feudal relations of property | Order-two rule (forces vs. relations) as the generative mechanism |
| by paving the way for more extensive and more destructive crises | Section I, paragraph on commercial crises | Order-two feedback loop: crisis 'solutions' generate bigger crises |
| What the bourgeoisie, therefore, produces, above all, is its own grave-diggers. | Section I, final paragraph | Order-two self-undermining mechanism and the inevitability claim |
| But it ever rises up again, stronger, firmer, mightier. | Section I, paragraph on organisation of proletarians into a class | Thin order-three trace: actor-level learning and re-organisation |
| These measures will of course be different in different countries. | Section II, before the 10-point program | Thin order-three trace: context-dependent adaptation of rules |
| Your very ideas are but the outgrowth of the conditions of your bourgeois production | Section II, reply to objections about freedom, culture and law | Order-four ideology critique: who defines the concepts |
| They merely express, in general terms, actual relations springing from an existing class struggle | Section II, on the theoretical conclusions of the Communists | Order-four asymmetry: self-applied materialism read as validation (epistemic privilege) |
| a portion of the bourgeois ideologists, who have raised themselves to the level of comprehending theoretically | Section I, paragraph on sections of the ruling class joining the revolutionary class | Text describes ideologists going over to the proletariat; reading it as the authors' self-location is an analyst inference |
| 1. Abolition of property in land and application of all rents of land to public purposes. | Section II, 10-point program | Policy/program genre component |
| WORKING MEN OF ALL COUNTRIES, UNITE! | Section IV, closing line | Polemical, agitational manifesto genre |

- **修订说明**：Applied the order-four directive (minor). (1) In o4.rationale, replaced the claim that the text 'places its own authors socially as bourgeois ideologists' with: the text describes a portion of bourgeois ideologists going over to the proletariat, and reading this as the authors' self-location is an analyst inference. Reason: keep what the text says separate from the analyst's inference. (2) Replaced 'the Communists' own conclusions are exempted' with: the text applies materialism to its own conclusions but treats that conditionedness as validating (epistemic privilege), never as a source of possible distortion. Reason: the earlier wording mischaracterised the asymmetry, since the text does not exempt itself but privileges itself. To support this, the fourth o4 quote was swapped for the 'merely express... actual relations' line, which shows the self-application directly. For consistency, the same correction was carried into order_structure, analysis_plan for order four, and classification_caveats, which had repeated the 'self-exemption' and 'authors' self-location' wording. Also added the required evidence array with located quotes. Presence judgments, scores, dominant orders, genres, structure outline and key terms are unchanged.


_本阶共 2 个版本，以上为最终版。_


## 一阶 · 证明理性

> 固定：定义、公理与推理规则　｜　开放：结论（可推导、可检验）
>
> 文本主张了什么？论证是否有效、前提是否可靠？如何检验？


> **原文在场判定：● 显性**　The text clearly does first-order work. It states general theses: the class-struggle thesis (Section I, opening), wage = cost of production (Section I, on the proletariat), and the inevitable fall of the bourgeoisie (Section I, closing). It gives explicit definitions ('Capital is... a social power' and 'Political power, properly so called, is merely...', both in Section II). It also builds explicit arguments against objections in Section II: a dilemma on 'self-earned property', a reductio and 'tautology' reply on laziness, the 'nine-tenths' argument, and a tu quoque on the family. Section I uses premise-to-conclusion chains, for example 'The essential condition... is... capital; the condition for capital is wage-labour... What the bourgeoisie, therefore, produces...'. The proof work is real but polemical. Premises are asserted and never tested, and no systematic data are used.
>
> - “the history of class struggles”
> - “Capital is, therefore, not a personal, it is a social power.”
> - “the condition for capital is wage-labour”
> - “another expression of the tautology”
> - “done away with for nine-tenths of the population”
> - “the victory of the proletariat are equally inevitable”

- **本阶结论**：At order one the Manifesto is explicitly propositional and argumentative, but its proof is polemical. It states universal theses: class struggle, wage = subsistence, immiseration, polarisation and an inevitable fall. It gives a few stipulative definitions, namely capital as social power and political power as class oppression. In Section II it runs well-shaped rebuttals: a dilemma, a reductio, the nine-tenths argument and a tu quoque. Inference quality varies. The dilemma and the definitional arguments are formally strong. The inevitability, ideology and capital-ownership arguments have clear gaps: a clash with the text's own 'common ruin' clause, a genetic fallacy, and an equivocation on 'social'. Premise reliability is the main weakness. The central empirical claims are asserted without data, and several are undercut by details the text itself reports (unions keeping up wages, the ten-hours' bill, peasant majorities, a renewing petty bourgeoisie). The most important propositions can be turned into falsifiable tests using wage, poverty, occupational and crisis data.

##### 文本在本阶的运作强度

- **得分**：0.50
- **说明**：Order-one work is clearly present in the form of theses, definitions and premise-to-conclusion chains. The clearest cases are the Section I syllogism ending in 'grave-diggers' and the Section II rebuttals. But this work serves persuasion and polemic, not rigorous demonstration. There is no systematic evidence, premises are never tested, and the necessity claims go beyond what the arguments support. This matches the order-zero profile (explicit, 0.55).

##### 原文证据

| 引文 | 位置 | 支撑 |
|---|---|---|
| The history of all hitherto existing societies is the history of class struggles. | Section I, opening sentence | P1, the main universal thesis, stated without qualification (A1). |
| or in the common ruin of the contending classes | Section I, paragraph 2 | The text's own second outcome of class struggle, which undercuts the necessity of 'equally inevitable' victory (A5, illogical item 1). |
| the price of a commodity, and therefore also of labour, is equal to its cost | Section I, paragraph on machinery and division of labour | P4, the cost-of-production premise of the wage argument, asserted as a law (A2). |
| pauperism develops more rapidly than population and wealth | Section I, near the end ('Hitherto, every form of society...') | P5, the immiseration premise on which A4 depends. No data are given. |
| Wage-labour rests exclusively on competition between the laborers. | Section I, final paragraph | The strong third premise of the grave-digger syllogism (A5). |
| Its fall and the victory of the proletariat are equally inevitable. | Section I, last sentence | P8, the necessity conclusion of A5. |
| they club together in order to keep up the rate of wages | Section I, paragraph on Trades Unions | A countervailing force the text itself records against P4/H1 (A2). |
| continually being upset again by the competition between the workers | Section I, paragraph on organisation into a political party | The text concedes that association only partly cancels competition, which weakens A5's premise. |
| Capital is, therefore, not a personal, it is a social power. | Section II, on capital and wage-labour | P9, the definitional conclusion of A7, which equivocates on 'social'. |
| private property is already done away with for nine-tenths of the population | Section II, 'You are horrified...' paragraph | P10, the unsourced quantitative premise of the dilemma rebuttal (A6). |
| another expression of the tautology | Section II, reply to the laziness objection | A8, which recasts the incentive objection as a tautology. |
| By freedom is meant... free trade, free selling and buying | Section II, on bourgeois freedom | A persuasive redefinition of 'freedom' (terms; illogical item 6). |
| The ruling ideas of each age have ever been the ideas of its ruling class. | Section II, reply to ideological charges | P12, the central premise of A9. |
| are not deserving of serious examination | Section II, 'The charges against Communism made from a religious...' | Dismissal of objections by their origin (A9, genetic fallacy). |
| They merely express, in general terms, actual relations | Section II, 'The theoretical conclusions of the Communists...' | Asymmetric self-application: the text treats its own conditioned ideas as revealing the truth (A9, illogical item 8). |
| Bourgeois marriage is in reality a system of wives in common | Section II, reply on 'community of women' | The tu quoque structure of A10. |
| The working men have no country. | Section II, reply on nationality | The first premise of A11. |
| must constitute itself the nation | Section II, reply on nationality | The text's own qualification of 'no country', which weakens A11. |
| merely the organised power of one class for oppressing another | Section II, after the ten-point programme | The stipulative definition that carries P13 (A12). |
| by means of despotic inroads on the rights of property | Section II, before the ten-point programme | The transitional coercion that A12 does not show to dissolve itself. |
| the peasants constitute far more than half of the population | Section III, 1.B Petty-Bourgeois Socialism | Undercuts P14's 'immense majority' (misinformed item 2). |

##### 缺口与盲区

- No empirical data are offered for any quantitative or trend claim: wages, pauperism, the 'nine-tenths', class shares or crisis severity.
- No operational definition of class, of exploitation, or of the 'association' that is the final goal.
- Predictions carry no timescale or failure conditions, so the text offers no route to its own refutation.
- Countervailing facts the text itself reports are never fed back into the main arguments: unions, the ten-hours' bill, adaptation to crises through new markets, and a renewing petty bourgeoisie.
- No argument for how centralised state power under the transitional programme gives up its political character.
- The positive content of the Communist proposals on family, education and allocation is mostly defined by negating bourgeois forms.

- **修订说明**：Revised in response to the order-four directive (minor) and checked against the revised order-zero profile. (1) Deleted the misinformed item claiming that 'Differences of age and sex have no longer any distinctive social validity' contradicts 'more or less expensive to use, according to their age and sex'. Read charitably, the passage says that social status distinctions are replaced by price differences, which is the text's point and not a contradiction. Reason: charitable reading. (2) In the A9 assessment and illogical item 8, replaced 'self-exemption' with 'asymmetric self-application': the text treats its own ideas as class-conditioned too ('merely express... actual relations'), but treats that conditioning as revealing the truth rather than as a possible source of distortion. This matches the corrected order-zero o4 rationale. (3) Prefixed the critiques that rely on outside knowledge with '(external standard)': Smith on market wages, the non-European/pre-literate societies item, the 1840s credit and currency theories of crisis, and later real-wage evidence on P5. Reason: keep the text separate from external knowledge. (4) Added a caveat to test T5: whether any historical case actually satisfies the antecedent 'class distinctions have disappeared' is itself contested, so a negative result can be challenged as not testing P13. (5) For consistency with the charitable-reading principle, softened the A2 'non sequitur' wording. The repulsiveness-wage step does not follow directly from cost-of-production pricing. It follows only if repulsiveness is read as a proxy for deskilling, which the text hints at ('lost all individual character, and consequently, all charm') but does not state. The same change was made to illogical item 5. (6) Added the evidence array required by the schema, with located quotes, which the previous version lacked. Terms, propositions, all other arguments and scores, the remaining critiques, tests T1–T4, the verdict and the analyst extensions are unchanged. Presence and text_engagement remain consistent with the order-zero profile (explicit, 0.55).

##### 关键词义

| 术语 | 定义/用法 | 歧义 |
|---|---|---|
| class struggle | An 'uninterrupted, now hidden, now open fight' between 'oppressor and oppressed' (freeman/slave, lord/serf, etc.). It ends 'either in a revolutionary re-constitution of society at large, or in the common ruin of the contending classes.' | 'Class' is used both for legal orders or estates (patricians, knights, guild-masters) and for economic positions in production (bourgeoisie/proletariat). No criterion for class membership is given. The text also admits a 'manifold gradation of social rank' in earlier epochs, which sits uneasily with the binary 'oppressor and oppressed'. |
| bourgeoisie | The class of 'industrial millionaires... the modern bourgeois'. It is equated with capital ('the bourgeoisie, i.e., capital'), and its condition of existence is 'the formation and augmentation of capital'. | It slides between a class of persons and an impersonal relation (capital). Sometimes it includes landlords, shopkeepers and pawnbrokers ('other portions of the bourgeoisie'). At other times it is set against the 'petty bourgeoisie' and the 'non-industrial bourgeois'. |
| proletariat | 'A class of labourers, who live only so long as they find work, and who find work only so long as their labour increases capital'. These labourers 'must sell themselves piece-meal'. | The text calls the proletarian movement that of the 'immense majority', yet it also notes that in France peasants are 'far more than half of the population'. It is left unclear whether 'proletariat' covers peasants and the sinking middle strata. |
| capital | 'That kind of property which exploits wage-labour'. It is 'a collective product' and 'not a personal, it is a social power.' | 'Social' moves through three meanings: 'socially produced' (a causal origin), 'social power' (control over others), and 'should be common property' (a norm). One word carries all three. |
| private property / bourgeois property / personal property | The theory is 'summed up' as 'Abolition of private property'. This is then narrowed to 'not the abolition of property generally, but the abolition of bourgeois property'. The text explicitly does not intend to abolish 'personal appropriation of the products of labour'. | The slogan says 'private property', but the argued target is 'bourgeois property/capital'. The scope of the abolition shifts with the needs of each rebuttal. |
| freedom | 'By freedom is meant, under the present bourgeois conditions of production, free trade, free selling and buying.' | This is a persuasive redefinition. The opponents' broader notion of freedom (conscience, person, press) is replaced with market freedom, and that narrower notion is then rejected. |
| individual / individuality | 'By “individual” you mean no other person than the bourgeois, than the middle-class owner of property.' | The text assigns this meaning to its opponents. It does not show that they actually use the word this way. |
| political power | 'Political power, properly so called, is merely the organised power of one class for oppressing another.' | The definition is stipulative. 'Public power' without a 'political character' is left undefined. The definition makes the withering-away conclusion true by definition, not by argument. |
| exploitation | Used without definition: 'naked, shameless, direct, brutal exploitation'; 'the exploitation of the many by the few'. | Never defined; there is no surplus-value concept in this text. It is applied to capital and labour, to parents and children, and to nation and nation. |
| inevitable | 'Its fall and the victory of the proletariat are equally inevitable.' | It is unclear whether this means logical necessity, a strong empirical tendency or rhetorical certainty. It conflicts with the text's own allowance of 'common ruin'. |

##### 命题

| 编号 | 表述 | 类型 | 角色 |
|---|---|---|---|
| P1 | The history of all hitherto existing societies is the history of class struggles between oppressor and oppressed. | 描述性 | 主论点 |
| P2 | Bourgeois society has simplified class antagonisms. Society is 'more and more splitting up into two great hostile camps', the bourgeoisie and the proletariat. | 预测性 | 分论点 |
| P3 | Feudal property relations became 'fetters' on productive forces and 'were burst asunder'. A 'similar movement' is happening now: modern productive forces revolt against bourgeois property relations, as periodic crises of over-production show. | 因果性 | 分论点 |
| P4 | Because labour is deskilled, the cost of production of a workman is almost entirely subsistence. 'The price of a commodity, and therefore also of labour, is equal to its cost of production', so wages tend toward subsistence (the average price is the 'minimum wage'). | 因果性 | 前提 |
| P5 | The modern labourer 'sinks deeper and deeper'. He becomes a pauper, and 'pauperism develops more rapidly than population and wealth.' | 描述性 | 前提 |
| P6 | The lower middle strata (small tradespeople, handicraftsmen, peasants) gradually sink into the proletariat. | 预测性 | 前提 |
| P7 | The bourgeoisie is 'unfit to rule' because it cannot assure an existence to its 'slave within his slavery'. | 规范性 | 分论点 |
| P8 | Capital depends on wage-labour, which 'rests exclusively on competition between the laborers'. Industry replaces that competition with association, so the bourgeoisie produces 'its own grave-diggers'. Its fall and the proletarian victory are 'equally inevitable'. | 预测性 | 主论点 |
| P9 | Capital is a collective product and 'not a personal, it is a social power'. Turning it into common property changes only its 'social character' and removes its 'class-character'. | 定义性 | 分论点 |
| P10 | Wage-labour creates no property for the labourer. Private property is 'already done away with for nine-tenths of the population', and it exists for the few only because the many have none. | 描述性 | 前提 |
| P11 | Communism takes away no one's power to appropriate products. It takes away only 'the power to subjugate the labour of others by means of such appropriation'. | 规范性 | 分论点 |
| P12 | Consciousness changes with material conditions, and 'the ruling ideas of each age have ever been the ideas of its ruling class.' So bourgeois objections based on freedom, culture, law and 'eternal truths' are expressions of class interest. | 因果性 | 分论点 |
| P13 | Political power is the organised power of one class to oppress another. So once classes are abolished, 'the public power will lose its political character'. | 预测性 | 分论点 |
| P14 | The proletarian movement is 'the self-conscious, independent movement of the immense majority, in the interests of the immense majority.' | 描述性 | 前提 |
| P15 | 'The working men have no country', and national differences 'are daily more and more vanishing' because of the world market. | 描述性 | 前提 |
| P16 | The bourgeois family rests 'on capital, on private gain'. Its complement is the practical absence of the family among proletarians, together with prostitution, and it will vanish with capital. | 因果性 | 分论点 |
| H1 | (Implicit premise, needed by A2, A4 and A5.) The labour market has a long-run equilibrium price set by reproduction cost, and no countervailing force (unions, legislation, productivity growth) moves wages lastingly above subsistence. | 因果性 | 隐含前提 |
| H2 | (Implicit premise, needed by A3 and A5.) The trends observed in the 1840s (concentration, deskilling, polarisation, worsening crises) will continue without reversal, and no new intermediate strata or stabilising mechanisms will emerge. | 预测性 | 隐含前提 |
| H3 | (Implicit premise, needed by A9.) Showing the class origin of an idea is enough to dismiss its validity. | 规范性 | 隐含前提 |
| H4 | (Implicit premise, needed by A5.) If the bourgeoisie falls, the only outcome is proletarian victory. This excludes the 'common ruin' the text itself mentions at the start. | 预测性 | 隐含前提 |

##### 论证链

| 编号 | 结论 | 前提 | 推理类型 | 隐含假设 | 所用证据 | 有效性 | 可靠性 | 简评 |
|---|---|---|---|---|---|---|---|---|
| A1 | P1 | Examples: ancient Rome (patricians, knights, plebeians, slaves) and the Middle Ages (lords, vassals, guild-masters, journeymen, serfs)、These groups 'stood in constant opposition to one another' | 归纳 | A few European cases stand for 'all' societies、Every social gradation is an oppressor/oppressed relation、Struggle between classes, rather than other factors, is the main content of history | Illustrative lists of European social orders. There are no non-European cases, no counter-cases and no measure of 'struggle'. | 0.30 | 0.50 | The text moves from a handful of European examples to a universal law ('all hitherto existing societies'). The examples themselves show 'a manifold gradation of social rank' and 'subordinate gradations', which complicates the binary of 'oppressor and oppressed' that the thesis needs. As a heuristic it is plausible. As a universal claim it is not established. |
| A2 | P4 | Machinery and division of labour reduce work to 'the most simple... knack'、So the cost of production of a workman is 'almost entirely' subsistence、'The price of a commodity, and therefore also of labour, is equal to its cost of production' | 演绎 | H1、Labour is priced like an ordinary reproducible commodity、Classical cost-of-production price theory holds for labour in the long run | None. The price premise is stated as a general law. | 0.75 | 0.35 | If the premises hold, wage ≈ subsistence follows. But the key premise is asserted without data, and the text itself notes countervailing forces: unions 'club together in order to keep up the rate of wages', and the 'ten-hours’ bill' was won. The further step, 'as the repulsiveness of the work increases, the wage decreases', does not follow directly from cost-of-production pricing. It follows only if repulsiveness is read as a proxy for deskilling. The text hints at that link ('lost all individual character, and consequently, all charm') but does not state it, so the step needs an unstated bridge. |
| A3 | P3 | The feudal means of production and exchange grew inside feudal society、At a certain stage feudal relations 'became so many fetters. They had to be burst asunder; they were burst asunder.'、'A similar movement is going on before our own eyes'、Periodic commercial crises of 'over-production' destroy products and productive forces | 类比 | The feudal-to-bourgeois transition is a valid model for the bourgeois-to-proletarian one、Over-production crises show a structural incompatibility between forces and relations, rather than cyclical, monetary or credit causes、H2: crises become 'each time more threateningly' worse | A narrative of the feudal transition and a general reference to crises ('It is enough to mention the commercial crises'). No dates, sizes or frequencies are given. | 0.40 | 0.50 | The argument rests on a single historical precedent and an abductive reading of crises. Over-production crises were real, so one premise is true. But one past case cannot carry the conclusion that the relations 'must burst'. The text itself says the bourgeoisie overcomes crises by conquering new markets, which shows the system can adapt. The claim of 'more extensive and more destructive' crises is asserted, not demonstrated. |
| A4 | P7 | To oppress a class, 'certain conditions must be assured to it under which it can, at least, continue its slavish existence'、Earlier oppressed classes rose (serf to member of the commune, petty bourgeois to bourgeois)、The modern labourer 'sinks deeper and deeper'; 'pauperism develops more rapidly than population and wealth' (P5)、So the bourgeoisie 'has to feed him, instead of being fed by him' | 演绎 | P5 holds as a lasting trend、The ability to keep the oppressed alive is a criterion of fitness to rule (a functional criterion presented as a normative verdict) | None for P5. The serf and petty-bourgeois cases serve only as contrasts. | 0.60 | 0.25 | The form is coherent: if a ruling class cannot reproduce its labouring class, its rule is unstable. But everything depends on P5, an unquantified empirical claim the text does not support. 'Unfit' also shifts from 'functionally unsustainable' to a normative verdict without saying so. |
| A5 | P8 | The essential condition of the bourgeoisie is the formation and augmentation of capital、'The condition for capital is wage-labour'、'Wage-labour rests exclusively on competition between the laborers'、Industry 'replaces the isolation of the labourers, due to competition, by their revolutionary combination, due to association'、So industry 'cuts from under its feet the very foundation' | 演绎 | 'Exclusively' is true: no other condition (property law, the state, dependence on the market) sustains wage-labour、Association removes competition among workers fully, not just partly、H4: the fall leads necessarily to proletarian victory | The earlier narrative of proletarian stages (Luddism, unions, national party, the ten-hours' bill). | 0.35 | 0.35 | This is the clearest syllogistic chain in the text, and it overreaches at two points. (1) The third premise is extremely strong, and the text itself concedes that organisation 'is continually being upset again by the competition between the workers themselves', so association only partly cancels competition. (2) Even if the fall is granted, 'equally inevitable' victory does not follow, because the opening paragraph admits a second outcome: 'the common ruin of the contending classes'. The text's own disjunction undercuts the necessity of the conclusion. |
| A6 | P10 (and the rebuttal that Communists do not abolish self-earned property) | The objection: Communists would abolish 'self-acquired, self-earned property'、Horn 1: if the objectors mean the property of the petty artisan or peasant, 'the development of industry has to a great extent already destroyed it'、Horn 2: if they mean bourgeois property, wage-labour 'creates capital', not property for the labourer、Private property 'is already done away with for nine-tenths of the population' | 演绎 | The two horns cover every form of property at issue (no surviving workers' savings, homes or small holdings)、The 'nine-tenths' figure is roughly right | A rhetorical figure ('nine-tenths') with no source. | 0.60 | 0.40 | A well-built dilemma that shifts the burden onto the objector. It weakens if the two horns are not exhaustive, and the text itself says petty property is destroyed only 'to a great extent', not completely. The quantitative premise has no data behind it. The rebuttal is strong in form and unverified in substance. |
| A7 | P9 | 'Capital is a collective product'、It can be set in motion only 'by the united action of all members of society'、So 'Capital is... a social power'、So turning it into common property changes only its social character | 演绎 | What is collectively produced should be collectively owned (a bridge from 'is' to 'ought')、'Social' means the same thing in 'social product' and in 'social power' | None. The argument is conceptual. | 0.35 | 0.50 | The argument equivocates on 'social'. That capital arises from cooperation is a plausible description. That it is power over others is a separate claim. That it should therefore become common property is a normative conclusion, which the premises cannot carry without an unstated principle. |
| A8 | Rebuttal: abolishing private property will not cause universal laziness | The objection: without private property all work will cease、If so, bourgeois society 'ought long ago to have gone to the dogs through sheer idleness'、Because 'those of its members who work, acquire nothing, and those who acquire anything, do not work'、So the objection is a 'tautology': no capital means no wage-labour | 演绎 | Wage-workers' motivation is not relevantly tied to property or income incentives、The sweeping premise about who works and who acquires is true | None. | 0.40 | 0.30 | The reductio misreads the objection. Under capitalism workers work for wages under the threat of want, so the objection concerns incentive and compulsion, not property ownership as such, and that threat is exactly what the objector says abolition would remove. Labelling the objection a 'tautology' redefines it instead of answering it. The middle premise is a hyperbolic generalisation. |
| A9 | P12, and the claim that ideological objections 'are not deserving of serious examination' | Consciousness 'changes with every change in the conditions of his material existence'、Intellectual production changes with material production、'The ruling ideas of each age have ever been the ideas of its ruling class'、Historical examples: Christianity overcoming the ancient religions, and rationalism defeating Christianity alongside the bourgeois revolution | 归纳 | H3: the class origin of a belief settles its validity、When ideological and material change occur together, the material change causes the ideological one | Two broad historical co-occurrences, plus a rhetorical question ('Does it require deep intuition...?'). | 0.30 | 0.50 | As a sociological generalisation it has some support. Used to dismiss objections, it commits the genetic fallacy, because where an idea comes from does not decide whether it is true. The examples show correlation, not the direction of causation. The premise also applies to the Communists' own conclusions, and here the text practises asymmetric self-application. It accepts that its own ideas are class-conditioned too: they 'merely express... actual relations springing from an existing class struggle'. But it treats that conditioning as revealing the truth, whereas the opponents' conditioning reveals distortion, and it gives no criterion for the difference. Order four takes this up in detail. |
| A10 | P16, and the rebuttal on 'community of women' | The bourgeois family rests on capital and private gain、Proletarian family ties are 'torn asunder' by industry、The bourgeois sees his wife as 'a mere instrument of production'、'Bourgeois marriage is in reality a system of wives in common' | 演绎 | Exposing the opponent's hypocrisy answers the charge、The family has no basis apart from property | General claims about bourgeois adultery and prostitution. No data. | 0.30 | 0.35 | This is mostly tu quoque and redescription. It shows, rhetorically, that the existing family falls short of its ideal. It does not say what positive arrangement would replace it; the only stated aim is to end women's status as 'mere instruments of production'. 'In its completely developed form this family exists only among the bourgeoisie' is a sweeping, unsupported empirical claim. |
| A11 | P15, and the rebuttal on abolishing nationality | 'The working men have no country'、'We cannot take from them what they have not got'、National differences are vanishing because of the world market and uniform production | 演绎 | Nationality is only a matter of property and legal belonging, not of identity or culture、The trend toward uniformity continues (H2) | An appeal to world-market trends, repeated from Section I. | 0.50 | 0.30 | Valid given its first premise. But that premise is asserted as fact and then immediately qualified: the proletariat 'must constitute itself the nation' and 'is, so far, itself national'. The qualification weakens the starting claim. |
| A12 | P13 | 'Political power, properly so called, is merely the organised power of one class for oppressing another'、The proletariat, as ruling class, sweeps away the old conditions of production and with them 'the conditions for the existence of class antagonisms and of classes generally'、So it 'will thereby have abolished its own supremacy as a class' | 演绎 | The definition captures every source of coercive power (no administrative, bureaucratic or party interest independent of class)、The 'despotic inroads' and centralisation in the State do not create a new ruling group | None. The argument is definitional. | 0.80 | 0.25 | The conclusion follows from the definition almost analytically, but the definition is stipulative and carries all the weight. The ten-point programme centralises credit, transport and production 'in the hands of the State' and allows 'despotic inroads'. The text never considers that this concentration might itself produce a new power interest, which is exactly the premise the argument most needs to rule out. |

##### Adler 四种批评


###### 知识不足

- (external standard) The wage argument (A2) relies on the classical cost-of-production theory but leaves out what that tradition had already said by 1848: market wages can stay above subsistence in growing economies, and wages vary with skill (Smith, Wealth of Nations, Bk I ch. 8). The text's own remark that unions 'keep up the rate of wages' points the same way and is not followed up.
- (external standard) The universal class-struggle thesis (A1) draws only on European (Roman and medieval) examples, though it claims 'all hitherto existing societies'. It does not engage with the non-European or pre-literate societies known at the time.
- (external standard) The crisis argument (A3) ignores rival explanations of commercial crises debated in the 1840s, such as credit, currency and banking explanations. So the reading of crises as 'over-production', a clash of forces and relations, is never compared with any alternative.

###### 知识错误

- (external standard) P5 ('pauperism develops more rapidly than population and wealth') is stated as fact without evidence. Later real-wage evidence for industrialising Britain from the mid-19th century does not support it as a lasting trend. At the least, the claim was unverified when written.
- P14 ('immense majority') clashes with the text's own statement that in France 'the peasants constitute far more than half of the population'. The text also classes peasants as 'not revolutionary, but conservative', so in 1848 the claimed majority is not a proletarian majority.
- 'In its completely developed form this family exists only among the bourgeoisie' and 'the practical absence of the family among the proletarians' are sweeping empirical claims with no support, and they are probably overstated.

###### 不合逻辑

- Inconsistent necessity. The opening allows two outcomes of class struggle, 'revolutionary re-constitution' or 'common ruin of the contending classes', yet A5 ends with proletarian victory as 'equally inevitable'. The fall of one class does not entail the victory of the other.
- Genetic fallacy (A9). Showing that ideas of freedom, justice and law arise from class conditions is used to declare objections 'not deserving of serious examination'. Where a belief comes from does not settle whether it is true.
- Equivocation on 'social' (A7): it moves from 'collective product' to 'social power' to 'should be common property', and the step from 'is' to 'ought' is never argued.
- Missed target in the laziness rebuttal (A8). The objection concerns incentives and compulsion. The reply treats it as a question about property ownership and calls it a 'tautology', which redefines the objection rather than answering it.
- Unstated bridge in A2. 'As the repulsiveness of the work increases, the wage decreases' does not follow directly from the cost-of-production premise. It needs the unstated assumption that repulsiveness tracks deskilling.
- Persuasive redefinition. 'Freedom' and 'individual' are given narrow bourgeois meanings ('free selling and buying'; 'the middle-class owner of property') and then rejected. This attacks a straw-man version of the opponents' concepts.
- Tu quoque in the family argument (A10). The opponents' hypocrisy (adultery, prostitution) is offered in place of an account of what Communism proposes.
- Asymmetric self-application. P12 makes all ideas class-conditioned, and the text accepts this for its own conclusions, which 'merely express... actual relations springing from an existing class struggle'. But it treats its own conditioning as revealing the truth and the opponents' as distorting, without stating a criterion that separates the two cases. Order four takes this up in detail.

###### 分析不完整

- The transition is never argued. The programme admits 'despotic inroads' and full centralisation 'in the hands of the State', but no argument shows that this concentration dissolves itself (A12) rather than becoming entrenched.
- There is no account of allocation, incentives or administration after private property is abolished, though this is the substance of the objections the text dismisses.
- The predictions (P2, P5, P6, P8) have no timescale, no measurable indicators and no conditions under which they would fail. As stated, they are hard to falsify.
- No criterion for class membership is given. So professionals ('physician, the lawyer... the man of science', now 'paid wage labourers'), overlookers, and the 'new class of petty bourgeois... ever renewing itself' in Section III cannot be clearly placed. That last group also runs against the two-camp simplification in P2.
- The countervailing evidence the text records itself (unions keeping up wages, the ten-hours' bill, the bourgeoisie overcoming crises through new markets) is never fed back into the arguments for immiseration and inevitability.
- The 'association, in which the free development of each is the condition for the free development of all' is the text's final goal, yet it is never defined or argued for.

##### 检验设计

| 对象 | 方法 | 证伪条件 |
|---|---|---|
| P5 (immiseration: pauperism grows faster than population and wealth) | Build time series for industrialising countries (Britain, France, Germany and the US, 1840–1914 and beyond): real wages deflated by a subsistence basket, pauper or poor-relief rates per capita, and GDP per capita. Compare the growth rate of pauperism with those of population and wealth. | If real wages rise over decades alongside GDP per capita while pauper rates per capita fall, then 'pauperism develops more rapidly than population and wealth' is refuted as a structural trend. |
| P4 (wage = cost of production ≈ subsistence) | Compare average and minimum wages with the cost of a subsistence basket across periods and skill levels. Measure wage dispersion by skill, and the effect of unionisation and legislation such as hours laws. | Any of the following refutes the law that the 'average price of wage-labour is the minimum wage': wages persistently and substantially above subsistence, wide and lasting skill premia, or sustained wage effects from collective bargaining. |
| P2 and P6 (polarisation into two camps; middle strata sink into the proletariat) | Use census occupational data to track, over long periods in advanced economies, the shares of the self-employed, small proprietors, peasants, salaried managers and professionals, and manual wage-earners. | If intermediate strata stay stable or grow (especially a growing salaried 'new middle class') with no convergence toward a bourgeoisie/proletariat binary, the simplification thesis is refuted. |
| P3 (crises recur 'each time more threateningly' because forces outgrow relations) | Date and measure commercial crises from the 1820s onward by output loss, duration and unemployment. Test whether severity rises steadily, and whether monetary and credit variables explain when crises occur better than indicators of over-production do. | The claim that crises show a terminal incompatibility is refuted if crises do not grow more severe over time, or are better explained by credit and monetary factors, especially given the long survival of capitalist property relations. |
| P8 and P13 (inevitability; political power withers once classes are abolished) | Run a comparative-historical test on cases where parties claiming to represent the proletariat took state power and centralised production. Check whether coercive state power declined, or whether a distinct administrative and party stratum with its own interests formed. Caveat: whether any such case actually satisfies the antecedent 'class distinctions have disappeared' is itself contested. Defenders can argue that no case reached that stage, so the coding criteria for the antecedent must be fixed before the test, or a negative result can be dismissed as not testing P13. | If coercive state power persists or grows, and a new privileged administrative stratum emerges after private ownership of the means of production is abolished, the claim that abolishing classes removes 'the political character' of public power is refuted. This holds only for cases that meet the pre-registered criteria for the antecedent. Long-run survival of capitalist societies without proletarian revolution refutes 'inevitable'. |

- **总体判断**：What holds up: several descriptive claims about the 1840s are plausible and partly true. These include deskilling under machinery, the destruction of guild and handicraft production, the globalisation of markets, recurring commercial crises and the growth of worker combinations. In form, the dilemma against the 'self-earned property' objection (A6) and the definitional argument on political power (A12) are tightly built. What is doubtful: the load-bearing empirical premises (P4 wage = subsistence, P5 pauperism outpacing wealth, P2 and P6 polarisation, P14 'immense majority') are asserted and never tested, and some conflict with the text's own statements. The key derivations also overreach. 'Equally inevitable' victory contradicts the text's own 'common ruin' alternative. The ideology argument dismisses objections by their origin and applies its premise to itself only asymmetrically. The capital-as-social-power argument equivocates, and the laziness reply misses the incentive objection. What should be suspended: the necessity claims ('inevitable', 'had to be burst asunder') and the post-revolutionary claims (the withering of political power, the free 'association'). These are definitional or prophetic and are not supported by the proofs offered, so they belong to order two (mechanism) and order four (goal-setting), not to order one.


### 分析者延伸（非原文内容，与上文严格分开）

| 要点 | 判定依据 |
|---|---|
| In the 1888 English edition Engels added a footnote limiting 'all hitherto existing societies' to 'all written history', citing later work on primitive communal societies (Haxthausen, Maurer, Morgan). That would be the authors' own retreat from the universal form of P1. The footnote is not in the supplied text, so it is not used as evidence above. | External bibliographic knowledge of the 1888 edition. The supplied text omits the prefaces and notes. |
| Because the order-one weakness lies in unverified empirical premises combined with necessity claims, P2, P5, P6 and P8 are better read as tendency statements within the order-two mechanism than as theorems. Recast as conditional tendencies ('absent countervailing organisation and legislation, wages tend toward...'), several become defensible and testable. | Analyst reconstruction from A2 and A5, and from countervailing details the text itself mentions (unions, the ten-hours' bill). |
| The wage = cost-of-production premise matches the Ricardian 'natural price of labour'. Marx later replaced it with the distinction between labour and labour-power and with a historically variable 'moral and historical element' in the value of labour-power, which partly answers critique A2. | External knowledge of Marx's later works (Wage-Labour and Capital; Capital Vol. I). Not in the supplied text. |
| For test T1, the long-run British real-wage literature is a ready dataset (e.g. the Feinstein series; the 'Engels' pause' debate, Allen 2009). It suggests stagnation up to about the 1840s and rising real wages afterwards, which bears directly on P5. | External economic-history knowledge, offered as a test resource. |


_本阶共 2 个版本，以上为最终版。_


## 二阶 · 生成理性

> 固定：状态变量与作用规则　｜　开放：历史与结果（开放）
>
> 现象是由哪些状态与规则、经由怎样的反馈回路“运行”出来的？


> **原文在场判定：● 显性**　Section I does order-two work directly. It names state magnitudes: markets, productive forces, capital, proletariat, middle strata, union, means of communication. It states rules in proportional and feedback language ('in proportion as... in the same proportion', 'reacted on', 'by paving the way for'). It runs a phase sequence in which proletarian stages and crisis episodes recur. Outcomes are presented as produced by the system rather than designed by anyone ('involuntary promoter', 'produces... its own grave-diggers'). The feudal-to-bourgeois transition is told as an earlier run of the same rule ('fetters... burst asunder'), and the text then applies that rule to the present ('A similar movement is going on before our own eyes'). The text also names an agency channel inside the mechanism: Communists 'bring to the front' common interests and 'instil' class recognition (Section II; Section IV). The end of Section II describes a self-cancelling dynamic of class rule. One limit: the text often turns open, generated outcomes into necessary ones ('had to be', 'inevitable'), and it never gives a quantity or a time constant.
>
> - “reacted on the extension of industry”
> - “in the same proportion the bourgeoisie developed”
> - “They had to be burst asunder; they were burst asunder.”
> - “more extensive and more destructive crises”
> - “continually being upset again by the competition”
> - “produces, above all, is its own grave-diggers”
> - “the clearest possible recognition of the hostile antagonism”


### 因果回路图

```mermaid
flowchart LR
  v0["Market"] -->|"+ ⧗"| v1["ProdForce"]
  v1["ProdForce"] -->|"+"| v0["Market"]
  v0["Market"] -->|"+"| v2["Capital"]
  v2["Capital"] -->|"+"| v1["ProdForce"]
  v1["ProdForce"] -->|"+ ⧗"| v3["Mismatch"]
  v4["PropRel"] -->|"+"| v3["Mismatch"]
  v3["Mismatch"] -->|"+"| v5["Crisis"]
  v5["Crisis"] -->|"-"| v1["ProdForce"]
  v5["Crisis"] -->|"+"| v0["Market"]
  v2["Capital"] -->|"+ ⧗"| v6["Concentr"]
  v6["Concentr"] -->|"+ ⧗"| v7["Sinking"]
  v1["ProdForce"] -->|"+ ⧗"| v7["Sinking"]
  v7["Sinking"] -->|"-"| v8["MidStrata"]
  v7["Sinking"] -->|"+"| v9["Prolet"]
  v2["Capital"] -->|"+"| v9["Prolet"]
  v9["Prolet"] -->|"+"| v2["Capital"]
  v1["ProdForce"] -->|"- ⧗"| v10["Wage"]
  v5["Crisis"] -->|"+"| v11["Precarity"]
  v1["ProdForce"] -->|"+"| v11["Precarity"]
  v10["Wage"] -->|"-"| v11["Precarity"]
  v11["Precarity"] -->|"+"| v12["Union"]
  v9["Prolet"] -->|"+ ⧗"| v12["Union"]
  v1["ProdForce"] -->|"+"| v13["Comms"]
  v13["Comms"] -->|"+"| v12["Union"]
  v14["WorkerComp"] -->|"-"| v12["Union"]
  v12["Union"] -->|"- ⧗"| v14["WorkerComp"]
  v12["Union"] -->|"+"| v10["Wage"]
  v15["BourgSplit"] -->|"+"| v16["PolEdu"]
  v16["PolEdu"] -->|"+ ⧗"| v12["Union"]
  v12["Union"] -->|"+"| v17["Reforms"]
  v15["BourgSplit"] -->|"+"| v17["Reforms"]
  v12["Union"] -->|"+ ⧗"| v18["Defection"]
  v7["Sinking"] -->|"+ ⧗"| v18["Defection"]
  v18["Defection"] -->|"+"| v12["Union"]
  v18["Defection"] -->|"+"| v19["Party"]
  v19["Party"] -->|"+"| v12["Union"]
  v19["Party"] -->|"+"| v20["PropFocus"]
  v20["PropFocus"] -->|"- ⧗"| v4["PropRel"]
  v12["Union"] -->|"+ ⧗"| v21["ProlPower"]
  v21["ProlPower"] -->|"+"| v22["Inroads"]
  v22["Inroads"] -->|"-"| v4["PropRel"]
  v4["PropRel"] -->|"-"| v22["Inroads"]
  v22["Inroads"] -->|"-"| v2["Capital"]
  v21["ProlPower"] -->|"+ ⧗"| v1["ProdForce"]
  v21["ProlPower"] -->|"- ⧗"| v23["ClassAnt"]
  v23["ClassAnt"] -->|"+ ⧗"| v21["ProlPower"]
  v4["PropRel"] -->|"+ ⧗"| v24["RulingIdea"]
  v0["Market"] -->|"- ⧗"| v25["NationDiff"]
  v12["Union"] -->|"- ⧗"| v26["UtopiaVal"]
```

- **本阶结论**：Order two is the Manifesto's core method. It specifies stocks (markets, productive forces, capital, proletariat, middle strata, union) and a cross-epoch rule ('fetters' that are 'burst asunder'). Reinforcing loops of market, industry and capital growth drive the system. Crisis is a balancing oscillation whose 'fix' (conquering new markets) makes later crises larger. Polarisation (L5), the ratchet of worker association against competition (L6), and the bourgeoisie's unintended arming of the proletariat (education, communications) together generate the grave-digger loop. At system level that loop is a long-delay balancing loop on capital. The text also states an explicit agency loop: defecting ideologists feed Communist theory and agitation, which accelerates proletarian union (L12). The text's own 'inevitable' outcome therefore depends partly on conscious party action, not only on material dynamics. At the end of Section II the transition is modelled as a runaway inroads loop competing with a self-liquidating loop of class rule. The main weakness at this order is that the text turns outcomes that depend on which loops dominate into necessities. It does so even though its own components include counter-loops (wage-keeping, reforms, a renewing petty bourgeoisie), an agency loop of variable strength, and a 'common ruin' attractor that it states once and then drops.

##### 文本在本阶的运作强度

- **得分**：0.90
- **说明**：The mechanism is explicit and drives the whole of Section I and the close of Section II. It shows in proportional rules, explicit feedback ('reacted on', 'paving the way for'), phase sequences, unintended self-undermining, and an explicitly named party-agency channel (Sections II and IV). The score falls short of 1 because there are no quantities, time constants or thresholds, and generated outcomes are repeatedly turned into necessities.

##### 原文证据

| 引文 | 位置 | 支撑 |
|---|---|---|
| This development has, in its time, reacted on the extension of industry | Section I, paragraph on Modern Industry establishing the world-market | Explicit two-way feedback between market and industry (L1). |
| in the same proportion the bourgeoisie developed, increased its capital | Section I, same paragraph | Proportional growth rule linking market extension to capital (R2, L2). |
| they became so many fetters. They had to be burst asunder; they were burst asunder. | Section I, paragraph on feudal relations of property | The cross-epoch fetter rule (R3), and the slide from a generated outcome to necessity ('had to be'). |
| A similar movement is going on before our own eyes. | Section I, opening of the sorcerer paragraph | The fetter rule is applied to bourgeois society (R3 generalised). |
| by paving the way for more extensive and more destructive crises | Section I, end of the crisis paragraph | A 'fixes that fail' loop: the crisis remedy amplifies later crises (L4). |
| continually being upset again by the competition between the workers themselves | Section I, paragraph on the organisation of the proletarians into a class | Worker competition counteracts union, giving a ratchet dynamic (R8, L6). |
| they club together in order to keep up the rate of wages | Section I, paragraph on Trades Unions | The Union → Wage counter-force recorded in the text (R17, L8). |
| it furnishes the proletariat with weapons for fighting the bourgeoisie | Section I, paragraph on the bourgeoisie in constant battle | BourgSplit → PolEdu → Union, an unintended arming of the opponent (R9). |
| the modern proletarians, thanks to railways, achieve in a few years | Section I, paragraph on the ever-expanding union of the workers | Communications compress the organisational delay from centuries to years. |
| comprehending theoretically the historical movement as a whole | Section I, paragraph on a portion of bourgeois ideologists going over | Defection supplies theoretical comprehension, feeding the Party/Theory variable (Defection → Party). |
| What the bourgeoisie, therefore, produces, above all, is its own grave-diggers. | Section I, final paragraph | The emergent self-undermining outcome (L7). |
| Its fall and the victory of the proletariat are equally inevitable. | Section I, final sentence | A loop-dependent outcome is fixed as a necessity. |
| or in the common ruin of the contending classes | Section I, second paragraph | The text's own second attractor, later suppressed (R18). |
| they point out and bring to the front the common interests of the entire proletariat | Section II, paragraph distinguishing Communists from other working-class parties | Explicit Party → Union link (R19). |
| the advantage of clearly understanding the line of march | Section II, same passage on the Communists' theoretical advantage | Theory is treated as a causal resource within the movement (Party variable). |
| instil into the working class the clearest possible recognition of the hostile antagonism | Section IV, German paragraph | Explicit Party → Union link through agitation (R19). |
| they bring to the front, as the leading question in each, the property question | Section IV, near the end | Party → PropFocus: struggle is redirected at property relations (R20). |
| outstrip themselves, necessitate further inroads upon the old social order | Section II, paragraph on despotic inroads | Runaway transition loop (R12, L10). |
| and will thereby have abolished its own supremacy as a class | Section II, paragraph on political power | Self-liquidating loop of class rule (R13, L11). |
| The ruling ideas of each age have ever been the ideas of its ruling class. | Section II, reply to ideological charges | Stated rule that ideas are downstream of material relations (R14), which sits in tension with R19 inside the text. |
| ever renewing itself as a supplementary part of bourgeois society | Section III, B. Petty-Bourgeois Socialism | An inflow to MidStrata that the polarisation loop (L5) omits. |

##### 缺口与盲区

- No magnitudes, rates, time constants or thresholds anywhere. For example, no level of Union or of party influence is specified at which revolution occurs, and no rate of crisis escalation is given.
- The counter-loops the text records (union wage-keeping, the ten-hours' bill, crisis relief through new markets) are treated as transient and never modelled as possibly dominant.
- Section III's petty bourgeoisie 'ever renewing itself' is an inflow to MidStrata that the polarisation loop in Section I leaves out.
- There is no limit on the market-conquest loop. The finite globe is implied ('over the whole surface of the globe') but never used as a constraint on L4.
- The text states two rules about ideas that it does not reconcile. R14 says ideas follow material conditions. R19 to R21 say party theory and agitation drive Union. The text gives no rule for when conscious agency can speed up or redirect the material dynamic, nor for what happens if it is weak.
- The State is not an actor with its own stock or interests. That matters most in the transition, where everything is centralised in it.
- The 'common ruin' attractor is stated once and then dropped, with no conditions given for choosing between outcomes.
- Post-transition dynamics (allocation, incentives, the 'association') have no state variables or rules.

- **修订说明**：Revised in response to the order-four directive (major) and checked against the revised orders zero and one. (1) Added the state variable 'Party' (Communist theoretical clarity and agitation) and the variable 'PropFocus' (the degree to which movements target property relations rather than instruments or 'the enemies of their enemies'). Added rules R19 (Party → Union, from 'point out and bring to the front the common interests' in Section II and 'instil into the working class the clearest possible recognition' in Section IV), R20 (Party → PropFocus, from 'bring to the front, as the leading question in each, the property question' in Section IV), and R21 (Defection → Party, from bourgeois ideologists 'comprehending theoretically the historical movement as a whole' at the end of Section I). All three are marked 原文明示. Added the matching causal links, plus PropFocus → PropRel (marked as text-locatable inference in the note, connected to the R10 stage gating), and the reinforcing loop L12 (Union → Defection → Party → Union). Reason: the link is in the text but had been recorded as analyst reconstruction, which undercounted what the text contains. (2) Removed the 'ideas → Union' item from analyst_extensions and kept only the Gramsci comparison there. (3) Rewrote text_model_vs_reconstruction and the related gap. The tension is now described as internal to the text, which states both R14 (ideas downstream) and an explicit party-agency channel without reconciling them. It is no longer described as a 'stated vs practised' gap that the analyst fills. R14's wording was adjusted to match. (4) In dynamics, the baseline emergent effect now notes that the text's 'inevitable' outcome depends in its own model on the strength of the agency loop L12, and a new scenario traces a weak agency loop. The leverage point on the property question now cites R20. Presence, evidence and the summary now mention the agency channel. (5) Added the evidence array the schema requires, with located quotes, which the previous version lacked. Presence quotes were shortened to 60 characters or fewer. (6) Upstream check. Order zero's change from 'self-exemption' to 'asymmetric self-application' and order one's corrections (deleting the age/sex item, labelling external standards, the A2 bridge wording, the T5 caveat) do not conflict with anything here. The new agency loop supports order one's A5/H4 critique, because inevitability rests on a loop of variable strength as well as on the opponent's fall. Presence (explicit) and text_engagement (0.9) stay consistent with the order-zero profile. All other variables, rules, links, loops L1 to L11, the remaining scenarios, the unintended consequences and the other extensions are unchanged.

##### 状态变量

| 名称 | 含义 | 类型 |
|---|---|---|
| Market | Extent of the (world) market and of demand. It grows from the discovery of America onward and through 'conquest of new markets'. | 存量 |
| ProdForce | Productive forces: machinery, steam, chemistry, railways, division of labour. The bourgeoisie 'cannot exist without constantly revolutionising' them. | 存量 |
| Capital | Accumulated capital, which the text equates with the bourgeoisie ('the bourgeoisie, i.e., capital'). Formation and augmentation of capital is its 'essential condition'. | 存量 |
| PropRel | Bourgeois property and production relations, plus the political constitution adapted to them. These are the 'conditions of bourgeois property'. | 制度/规则 |
| Mismatch | How far the productive forces have outgrown the property relations, i.e. how much the relations act as 'fetters' ('too powerful for these conditions'). | 存量 |
| Crisis | Periodic commercial crises of over-production that destroy products and productive forces. They return 'each time more threateningly'. | 流量 |
| Concentr | Concentration of property and production 'in a few hands', and the political centralisation that goes with it. | 存量 |
| MidStrata | The lower middle class: small tradespeople, shopkeepers, handicraftsmen, peasants. | 存量 |
| Sinking | Rate at which the middle strata (and parts of the ruling class) are 'precipitated into the proletariat'. | 流量 |
| Prolet | Size and concentration of the proletariat, labourers who 'live only so long as they find work'. | 存量 |
| Wage | Wage level. The text says it tends to subsistence and becomes 'ever more fluctuating' as crises recur. | 流量 |
| Precarity | How precarious workers' livelihoods are. Machinery and crises make it 'more and more precarious'. | 感知/预期 |
| WorkerComp | Competition among workers. Wage-labour 'rests exclusively' on it, and it repeatedly 'upsets' organisation. | 参数 |
| Union | Proletarian union, organisation and class consciousness, running from local combinations to trades unions to a national class party. | 存量 |
| Comms | Means of communication (railways etc.) that 'place the workers of different localities in contact'. | 存量 |
| BourgSplit | The bourgeoisie's battles with the aristocracy, with its own backward sections, and with foreign bourgeoisies. | 参数 |
| PolEdu | The political and general education the bourgeoisie supplies to the proletariat when it appeals to it for help. | 存量 |
| Reforms | Legislative recognition of particular worker interests, e.g. the ten-hours' bill. | 制度/规则 |
| Defection | Sections of the ruling class, especially 'bourgeois ideologists', who go over to the revolutionary class. | 流量 |
| Party | Communist theoretical clarity and agitation: the 'advantage of clearly understanding the line of march', bringing common interests 'to the front', and instilling 'the clearest possible recognition' of class antagonism. | 存量 |
| PropFocus | The degree to which movements target the property relations themselves, as against machines, imported wares or 'the enemies of their enemies'. The property question is made 'the leading question in each'. | 感知/预期 |
| ProlPower | Proletarian political supremacy, 'the proletariat organised as the ruling class'. | 制度/规则 |
| Inroads | 'Despotic inroads on the rights of property' that 'outstrip themselves' (the transitional measures). | 流量 |
| ClassAnt | Existence of classes and class antagonisms. This is the condition for political power, which the text defines as class power. | 存量 |
| RulingIdea | The ruling ideas of the age. They change 'in proportion as material production is changed'. | 感知/预期 |
| NationDiff | National differences and antagonisms, which are 'daily more and more vanishing'. | 存量 |
| UtopiaVal | The practical and theoretical value of critical-utopian systems. | 感知/预期 |

##### 生成规则

| 编号 | 规则 | 类型 | 来源 |
|---|---|---|---|
| R1 | Expansion of markets and demand drives the revolutionising of production (guild → manufacture → Modern Industry), and Modern Industry in turn widens the world market. | 经济 | 原文明示 |
| R2 | The bourgeoisie (capital) grows 'in the same proportion' as industry, commerce, navigation and railways extend. It must keep revolutionising the instruments of production in order to exist. | 经济 | 原文明示 |
| R3 | Fetter rule, generalised across epochs. Productive forces develop inside the existing property relations. At a 'certain stage' the relations become incompatible 'fetters', and they are 'burst asunder' and replaced by relations adapted to the forces. The text applies this rule first to feudalism and then to bourgeois society. | 物理/技术 | 原文明示 |
| R4 | When forces outgrow bourgeois relations, periodic over-production crises break out and destroy products and productive forces. The bourgeoisie gets out of each crisis by destroying productive forces and by conquering new markets or exploiting old ones more thoroughly, which prepares 'more extensive and more destructive crises'. | 经济 | 原文明示 |
| R5 | The proletariat grows 'in proportion as' capital grows. Concentration of capital and new methods of production push the middle strata (and parts of the ruling class) down into the proletariat. | 经济 | 原文明示 |
| R6 | Deskilling through machinery and division of labour reduces the labourer's cost of production to subsistence. Price equals cost of production, so wages tend to subsistence, and crises and competition make wages 'ever more fluctuating'. | 经济 | 原文明示 |
| R7 | Concentration, equalised conditions, low and fluctuating wages and precarious livelihoods turn individual collisions into class collisions. Workers form combinations, and improved communications (railways) shrink the time needed for national union from 'centuries' to 'a few years'. | 行为 | 原文明示 |
| R8 | Competition among workers keeps breaking up their organisation. The organisation keeps re-forming 'stronger', and association gradually replaces isolation, which removes the basis of wage-labour. | 行为 | 原文明示 |
| R9 | In its battles (with the aristocracy, with its own sections, with foreign bourgeoisies) the bourgeoisie has to appeal to the proletariat. That supplies the proletariat with political education, i.e. 'weapons'. Divisions inside the bourgeoisie let organised workers win legislation (the ten-hours' bill). | 制度 | 原文明示 |
| R10 | Stage gating. In the early stage, workers attack 'the instruments of production themselves' and are mobilised by the bourgeoisie against its enemies, so 'every victory so obtained is a victory for the bourgeoisie'. Only a mature Union turns the target to the bourgeoisie and its conditions of production. | 行为 | 原文明示 |
| R11 | As the decisive hour nears, dissolution in the ruling class makes a section, especially bourgeois ideologists, defect to the proletariat, repeating the nobility's earlier defection to the bourgeoisie. | 行为 | 原文明示 |
| R12 | Under proletarian supremacy, despotic inroads on property 'outstrip themselves' and 'necessitate further inroads upon the old social order'. This is a self-propelling process of transformation. | 制度 | 原文明示 |
| R13 | Political power is the power of one class to oppress another. When the ruling proletariat abolishes the conditions for classes, it thereby abolishes its own supremacy as a class. | 制度 | 原文明示 |
| R14 | Ideas change with material conditions. Ruling ideas are those of the ruling class, and the dissolution of old ideas 'keeps even pace' with the dissolution of old conditions. In this stated rule ideas are a dependent variable. The text separately states R19 to R21, in which theory acts as a causal input, and does not reconcile the two. | 认知 | 原文明示 |
| R15 | The world market and uniform production erode national differences, and proletarian supremacy speeds this up. | 经济 | 原文明示 |
| R16 | The significance of utopian systems 'bears an inverse relation' to how far the real class struggle has developed. | 叙事 | 原文明示 |
| R17 | Wage-keeping by unions acts against immiseration. When organisation raises or protects wages, it also reduces the precarity the text names as a driver of class collisions. The text gives both links but never connects them into a loop. | 行为 | 原文隐含 |
| R18 | Class struggle has two possible outcomes: 'revolutionary re-constitution' or 'common ruin of the contending classes'. The Section I conclusion ('equally inevitable') suppresses the second branch. | 叙事 | 原文隐含 |
| R19 | Party agency. Communists, who have 'the advantage of clearly understanding the line of march', 'point out and bring to the front the common interests of the entire proletariat' and 'instil into the working class the clearest possible recognition of the hostile antagonism'. This strengthens and unifies proletarian union across nations and stages. | 认知 | 原文明示 |
| R20 | In every movement Communists 'bring to the front, as the leading question in each, the property question', which directs mobilisation at the property relations. | 制度 | 原文明示 |
| R21 | Defecting bourgeois ideologists, 'who have raised themselves to the level of comprehending theoretically the historical movement as a whole', supply the movement with theoretical comprehension, which feeds the Party/Theory stock. | 认知 | 原文明示 |

##### 因果链接

| 从 | 到 | 极性 | 时滞 | 说明 |
|---|---|---|---|---|
| Market | ProdForce | + | long | 'the markets kept ever growing... Thereupon, steam and machinery revolutionised industrial production' (R1). |
| ProdForce | Market | + | short | 'Modern industry has established the world-market'; cheap commodities batter down 'Chinese walls' (R1). |
| Market | Capital | + | short | As commerce and railways extend, 'in the same proportion the bourgeoisie developed, increased its capital' (R2). |
| Capital | ProdForce | + | short | The bourgeoisie 'cannot exist without constantly revolutionising the instruments of production' (R2). |
| ProdForce | Mismatch | + | long | Forces 'have become too powerful for these conditions, by which they are fettered' (R3). |
| PropRel | Mismatch | + | none | The more rigidly bourgeois property relations persist, the more they act as fetters: 'The conditions of bourgeois society are too narrow' (R3). |
| Mismatch | Crisis | + | short | The 'revolt of modern productive forces against modern conditions of production' appears as periodic over-production crises (R4). |
| Crisis | ProdForce | - | short | 'inforced destruction of a mass of productive forces' (R4). |
| Crisis | Market | + | short | The bourgeoisie overcomes crises 'by the conquest of new markets, and by the more thorough exploitation of the old ones' (R4). |
| Capital | Concentr | + | long | 'has agglomerated production, and has concentrated property in a few hands' (R5). |
| Concentr | Sinking | + | long | Small capital 'is swamped in the competition with the large capitalists' (R5). |
| ProdForce | Sinking | + | long | 'their specialized skill is rendered worthless by the new methods of production' (R5). |
| Sinking | MidStrata | - | none | The middle strata 'sink gradually into the proletariat'. |
| Sinking | Prolet | + | none | 'Thus the proletariat is recruited from all classes of the population.' |
| Capital | Prolet | + | short | 'In proportion as the bourgeoisie, i.e., capital, is developed, in the same proportion is the proletariat... developed' (R5). |
| Prolet | Capital | + | short | 'the condition for capital is wage-labour'; workers find work 'only so long as their labour increases capital'. |
| ProdForce | Wage | - | long | Deskilling cuts the labourer's cost of production to subsistence, so wages fall (R6). |
| Crisis | Precarity | + | short | 'the resulting commercial crises, make the wages of the workers ever more fluctuating' (R6). |
| ProdForce | Precarity | + | short | 'The unceasing improvement of machinery... makes their livelihood more and more precarious.' |
| Wage | Precarity | - | none | Wages reduced 'to the same low level' go with precarious livelihoods. Implied by the text's grouping of these conditions. |
| Precarity | Union | + | short | The collisions then 'take more and more the character of collisions between two classes. Thereupon the workers begin to form combinations' (R7). |
| Prolet | Union | + | long | The proletariat 'becomes concentrated in greater masses, its strength grows, and it feels that strength more.' |
| ProdForce | Comms | + | short | Improved means of communication 'are created by modern industry'. |
| Comms | Union | + | short | Railways let the union happen 'in a few years' instead of 'centuries'. The delay is compressed (R7). |
| WorkerComp | Union | - | short | Organisation 'is continually being upset again by the competition between the workers themselves' (R8). |
| Union | WorkerComp | - | long | Industry 'replaces the isolation of the labourers, due to competition, by their revolutionary combination, due to association' (R8). |
| Union | Wage | + | short | Workers 'club together in order to keep up the rate of wages' (R17, a counter-force recorded in the text). |
| BourgSplit | PolEdu | + | short | In its battles the bourgeoisie 'is compelled to appeal to the proletariat... furnishes the proletariat with weapons' (R9). |
| PolEdu | Union | + | long | Political education drags the proletariat into 'the political arena' (R9). |
| Union | Reforms | + | short | Organisation 'compels legislative recognition of particular interests... Thus the ten-hours’ bill' (R9). |
| BourgSplit | Reforms | + | none | Reforms are won 'by taking advantage of the divisions among the bourgeoisie itself'. |
| Union | Defection | + | long | As the decisive hour nears, 'a small section of the ruling class cuts itself adrift' (R11). |
| Sinking | Defection | + | long | Ruling-class sections thrown down 'supply the proletariat with fresh elements of enlightenment'. |
| Defection | Union | + | short | Defectors join 'the revolutionary class, the class that holds the future in its hands', which directly enlarges the movement. |
| Defection | Party | + | short | Defecting ideologists are those 'comprehending theoretically the historical movement as a whole', so they feed the Party/Theory stock (R21). |
| Party | Union | + | short | Communists 'point out and bring to the front the common interests of the entire proletariat' (Section II) and 'instil into the working class the clearest possible recognition of the hostile antagonism' (Section IV) (R19). |
| Party | PropFocus | + | short | 'they bring to the front, as the leading question in each, the property question' (Section IV) (R20). |
| PropFocus | PropRel | - | long | Inference locatable in the text: the property question is brought forward so that struggle targets the property relations, rather than 'the instruments of production themselves' or 'the enemies of their enemies' (R10). Its effect on PropRel is realised through ProlPower and Inroads. |
| Union | ProlPower | + | long | 'organisation of the proletarians into a class, and consequently into a political party' leads to the 'conquest of political power'. |
| ProlPower | Inroads | + | short | Political supremacy is used 'to wrest, by degrees, all capital from the bourgeoisie' through 'despotic inroads' (R12). |
| Inroads | PropRel | - | short | The inroads attack 'the rights of property, and... the conditions of bourgeois production'. |
| PropRel | Inroads | - | short | The measures 'outstrip themselves, necessitate further inroads upon the old social order'. Disrupting the old order calls for more inroads (R12). |
| Inroads | Capital | - | short | 'wrest... all capital from the bourgeoisie'. |
| ProlPower | ProdForce | + | long | 'to increase the total of productive forces as rapidly as possible'. |
| ProlPower | ClassAnt | - | long | Sweeping away the old conditions of production sweeps away 'the conditions for the existence of class antagonisms' (R13). |
| ClassAnt | ProlPower | + | long | Political power is class power. Without classes the proletariat 'will thereby have abolished its own supremacy as a class' (R13). |
| PropRel | RulingIdea | + | long | 'The ruling ideas of each age have ever been the ideas of its ruling class' (R14). The stated rule runs one way only. |
| Market | NationDiff | - | long | National differences vanish 'owing to... the world-market' (R15). |
| Union | UtopiaVal | - | long | Utopian significance 'bears an inverse relation to historical development' (R16). |

##### 反馈回路

| 编号 | 类型 | 路径 | 运作机制 |
|---|---|---|---|
| L1 | 增强 | Market、ProdForce、Market | Markets outgrow guild and manufacture, which brings in machinery, and Modern Industry then creates the world market, which 'reacted on the extension of industry'. This is the text's engine of exponential bourgeois expansion, running from 'the discovery of America' to 'a world after its own image'. |
| L2 | 增强 | Capital、ProdForce、Market、Capital | Capital must keep revolutionising production. More productive forces open more markets, and wider markets enlarge capital. This loop produces 'everlasting uncertainty and agitation' and 'All that is solid melts into air': the continuous upheaval comes out of the system's own growth. |
| L3 | 调节 | ProdForce、Mismatch、Crisis、ProdForce | When forces overshoot the property relations, crisis destroys part of the forces and lowers the tension for a while. The behaviour is oscillation, the 'periodical return' of crises, in which society is thrown 'back into a state of momentary barbarism' and then recovers. |
| L4 | 增强 | Crisis、Market、ProdForce、Mismatch、Crisis | This is the 'fix that fails'. Each crisis is overcome by conquering new markets, which expands the forces and sets up a larger mismatch, i.e. 'paving the way for more extensive and more destructive crises, and... diminishing the means whereby crises are prevented'. Combined with L3, the text claims the saw-tooth grows taller with each cycle ('each time more threateningly'). |
| L5 | 增强 | Capital、Concentr、Sinking、Prolet、Capital | Accumulation concentrates property and ruins small producers, which swells the wage-labour supply that capital needs. The result is polarisation into 'two great hostile camps'. The text treats this as one-way, although Section III also mentions a petty bourgeoisie 'ever renewing itself', an inflow the loop leaves out. |
| L6 | 增强 | Union、WorkerComp、Union | Association weakens competition among workers, and weaker competition lets association grow. In the short run competition keeps 'upsetting' the organisation, so the loop moves like a ratchet: setbacks, then recovery 'stronger, firmer, mightier'. 'The real fruit... lies, not in the immediate result, but in the ever-expanding union.' |
| L7 | 调节 | Capital、Prolet、Union、ProlPower、Inroads、Capital | This is the grave-digger loop. The growth of capital produces the class that, once organised and in power, takes capital away. At the level of the whole system it is a long-delay balancing loop on capital, which the text expresses as 'produces... its own grave-diggers'. The delay is long and variable and is set by how fast Union matures. The text shortens it by pointing to railways and to party agitation (L12). |
| L8 | 调节 | Union、Wage、Precarity、Union | Built from links stated in the text but never joined there. Unions 'keep up the rate of wages', which reduces the precarity the text names as the trigger for class combination, and so dampens radicalisation. The text records the components (wage-keeping, the ten-hours' bill) but treats their gains as 'only for a time' and never runs this loop. |
| L9 | 增强 | Union、Defection、Union | As the movement grows, the ruling class starts to dissolve and its members defect, which directly strengthens the movement further. The pattern is a late, tipping-point acceleration 'when the class struggle nears the decisive hour'. |
| L10 | 增强 | Inroads、PropRel、Inroads | After the conquest of power, measures that look 'economically insufficient and untenable' make the old order unworkable and so force further inroads. The transformation runs away under its own momentum ('outstrip themselves'). |
| L11 | 调节 | ProlPower、ClassAnt、ProlPower | The proletariat's class rule removes the class antagonisms on which its class rule depends, so it is self-liquidating and goal-seeking toward zero political power. The text claims L11 wins over L10 and over any entrenchment of the centralised State, but it does not model why. |
| L12 | 增强 | Union、Defection、Party、Union | This is the agency loop, explicit in the text. A growing movement draws in bourgeois ideologists 'comprehending theoretically the historical movement as a whole'. Their comprehension feeds Communist theory and agitation, which 'bring to the front the common interests' and 'instil... the clearest possible recognition of the hostile antagonism', strengthening Union further. Unlike L9, the gain passes through theoretical clarity, so it unifies local and national struggles and, through PropFocus, points them at property relations. In the text's own model, how fast Union matures, and therefore how long L7 takes, depends partly on this conscious loop and not only on material dynamics. |

##### 情景推演

| 情景 | 演化轨迹 | 涌现效应 |
|---|---|---|
| Baseline: the text's own run of Section I (1500s to 1848 and beyond) | Phase 1: overseas markets → manufacture → steam and Modern Industry (L1/L2 accelerating); feudal relations become fetters and are burst. Phase 2: bourgeois expansion with periodic crises (L3), each overcome by conquering markets (L4), with growing amplitude. Phase 3: concentration and sinking middle strata polarise society (L5). The proletariat goes through stages: individual revolt and machine-breaking, then mobilisation directed by the bourgeoisie, then trades unions, then a national class party (L6, accelerated by Comms). Phase 4: the ruling class dissolves, ideologists defect and party agitation intensifies (L9, L12). Open revolution follows and ProlPower is established, closing L7. | Nobody designs the outcome. The bourgeoisie is the 'involuntary promoter' of its own replacement. The text nonetheless fixes this generated trajectory as 'equally inevitable'. Yet in its own model the crossing of the revolutionary threshold depends on how strong Union grows, and that depends partly on the conscious agency loop L12 (Party theory and agitation), not only on material loops. A loop-dependent and agency-dependent outcome is presented as a law. |
| Weak agency loop: Party clarity and agitation fail to take hold (L12 weak) | Material loops proceed as in the baseline: crises escalate and polarisation advances. But without the Party stock bringing common interests and the property question 'to the front', Union stays fragmented into local and national struggles, is repeatedly 'upset' by worker competition, and keeps the early-stage targets of R10 (instruments, 'the enemies of their enemies'). PropFocus stays low, so even successful mobilisations accumulate partly as bourgeois victories or are channelled into reforms. | In the text's own components, the time constant of L7 lengthens and the system drifts toward either the reform-containment pattern (L8) or the 'common ruin' branch (R18). The text's insistence on agitation implies that its authors did not treat material dynamics as sufficient by themselves. This is in tension with 'inevitable' and with R14. |
| Crisis management by market conquest (the bourgeoisie's own policy lever) | Crisis at t1 → destruction plus new markets → recovery and expansion of forces → larger crisis at t2 → new conquest → and so on. The text claims each cycle lowers 'the means whereby crises are prevented'. | Policy resistance: the remedy enlarges the problem (L4 overpowers L3). Relief is short-term and the cost long-term, the classic 'fixes that fail' pattern, stated explicitly in the text. |
| Early-stage mobilisation under bourgeois leadership (R10) | Workers form an 'incoherent mass' broken up by competition. They are set in motion by the bourgeoisie against monarchy and landowners, and they attack machines and imported wares. Their victories accumulate as bourgeois victories, while PolEdu builds up as a side-effect (BourgSplit → PolEdu → Union). | The same mobilisation strengthens the opponent in the short run and builds the proletariat's capacity in the long run. The time delay reverses who gains: 'every victory so obtained is a victory for the bourgeoisie', yet the bourgeoisie 'furnishes the proletariat with weapons'. |
| Compression of the organisational delay by communications | Medieval burghers took 'centuries' to unite because of 'miserable highways'. Railways cut the time for the proletariat's national union to 'a few years'. Union rises steeply soon after Comms expands. | A technology built for capital's circulation lowers the time constant of the anti-capital loop (L7), so capital's own infrastructure speeds up its counter-loop. |
| Successful wage-keeping and reforms (running the links the text records: Union → Wage, Union → Reforms) | Unions keep up wages and win the ten-hours' bill, and precarity falls for organised sections. In the text's own link structure this weakens the Precarity → Union driver (L8). The text itself says only that such victories hold 'only for a time' and does not trace this trajectory further. | Gains won by organisation may weaken the drive behind further radicalisation, a balancing loop present in the text's components but not acknowledged. Section III's critique of 'bourgeois Socialism' (administrative reforms that leave capital and labour untouched) shows the authors saw reform as a containment strategy. They answer it with agitation (Party → PropFocus) rather than by modelling it as a loop that could dominate. |
| Unresolved fall: the text's suppressed 'common ruin' branch (R18) | Suppose L4 drives crises up while Union stays below the level needed for power, because of WorkerComp, a petty bourgeoisie that keeps renewing itself, a weak L12, or the 'dangerous class' acting as a 'bribed tool of reactionary intrigue'. Then the bourgeoisie's capacity can fall without ProlPower being formed. | Under the text's own opening sentence, the system has two attractors, reconstitution or mutual ruin. Which one is reached depends on how fast Union grows, including through party agency, relative to crisis escalation. This contradicts the single-outcome 'inevitable' of the Section I conclusion. |
| Post-revolution transition (end of Section II) | ProlPower → despotic inroads that outstrip themselves (L10, runaway), plus centralisation of credit, transport and production in the State, while ClassAnt falls (L11). The text's endpoint: the public power loses its political character, and an 'association' follows. | Two loops compete: a runaway expansion of inroads and centralisation, and a self-liquidating loop of class rule. The text asserts that L11 wins, but it has no variable for the interests of those who hold centralised power. The Party appears in the text only as a carrier of the proletariat's interests ('no interests separate and apart'), never as a possible holder of interests of its own. Whether the State withers or entrenches is therefore not determined within the text's own model. |

##### 非预期后果

- The bourgeoisie, seeking accumulation, creates and concentrates its own 'grave-diggers' (it is the 'involuntary promoter' of association).
- Crisis remedies (new markets, more thorough exploitation) prepare larger crises and remove the means of prevention.
- The bourgeoisie's appeals to the proletariat in its political battles educate and arm its enemy.
- The dissolution of the ruling class supplies the opposing movement with theoreticians (defecting bourgeois ideologists), who strengthen the very agitation directed against that class.
- Communications built for commerce let scattered local struggles centralise into one national class struggle within years.
- Early proletarian mobilisation produces victories for the bourgeoisie, and workers attack machines instead of the relations of production.
- Disciples of revolutionary utopian founders form 'mere reactionary sects' as the real movement develops, so the value of utopian systems reverses over time.
- German 'True' Socialism, a radical literary import, served absolute governments as a 'scarecrow' against the bourgeoisie and protected petty-bourgeois interests.
- Feudal Socialism, in denouncing the bourgeoisie for creating a 'revolutionary proletariat', reveals that its own objection is to revolution and not to exploitation.
- (Text components, not noted by the text) Union wage gains and reforms such as the ten-hours' bill may reduce the precarity the text names as the driver of class combination.

##### 杠杆点

| 要点 | 原因 |
|---|---|
| The ratio of association to competition among workers (Union ↔ WorkerComp, L6) | The text calls 'the ever-expanding union of the workers' the 'real fruit' of struggle, and says wage-labour 'rests exclusively' on competition among workers. Moving this ratio changes which loop dominates the whole system (L7). |
| Party theory and agitation (Party → Union, L12) | The text names this as the Communists' distinguishing role: bringing common interests 'to the front' across nations and stages, and instilling 'the clearest possible recognition' of antagonism. In the text's own model it is the one conscious lever that speeds up Union's maturation and unifies it, and therefore shortens the delay of L7. |
| Shortening delays through communications and international linkage | Railways shorten the organisational time constant from centuries to years. 'United action, of the leading civilised countries at least' is named as one of the first conditions of emancipation. A faster Union loop can overtake the crisis-escalation loop. |
| Using splits within the bourgeoisie (BourgSplit → PolEdu, Reforms) | The text tells Communists to use 'the social and political conditions that the bourgeoisie must necessarily introduce' as weapons, and notes that reforms are won through bourgeois divisions. The opponent's internal conflict becomes an input to proletarian capacity. |
| Bringing the property question to the front in every movement (Party → PropFocus, R20) | PropRel is the fetter that crises run against. Making it 'the leading question in each' movement points mobilisation at the relation, not at instruments (machines) or 'the enemies of their enemies' (R10). It also counters the containment strategy of reform-only 'bourgeois Socialism'. |
| Targeting the weakest link: Germany on the eve of a bourgeois revolution | The text expects the bourgeois revolution there, under 'more advanced conditions' and with a 'more developed proletariat', to be the immediate 'prelude' to a proletarian one. This is an intervention point where two transitions could be stacked in time. |

- **文本模型 vs 重建模型**：The text's model is a narrated, phase-sequenced dialectic. It expresses feedback through proportional language ('in proportion as... in the same proportion') and through ironic reversal (weapons turned back on the bourgeoisie, the sorcerer who cannot control his spells). It runs a single trajectory to a predetermined endpoint. Making the loop polarities explicit brings out four differences. (1) At system level the grave-digger mechanism is a long-delay balancing loop on capital (L7). Its timing depends on Union's growth rate, which the text cannot fix. That growth is held back by worker competition (R8) and potentially by the wage-protection loop L8. (2) The text's own components contain counter-loops that it treats as transient: wage-keeping, the ten-hours' bill, a renewing petty bourgeoisie, crisis relief through new markets. In the text these never become structural, so 'generated' outcomes become 'inevitable' at three points: 'had to be burst asunder', 'bound to be exploded', 'equally inevitable'. (3) The opening sentence gives two attractors (reconstitution or common ruin), while the conclusion keeps only one. (4) The text holds two rules about ideas side by side. R14 makes ideas an output of material conditions ('The ruling ideas of each age have ever been the ideas of its ruling class'). R19 to R21 make theory a causal input: Communists with 'the advantage of clearly understanding the line of march' bring common interests and the property question 'to the front' and 'instil' class recognition, and defecting ideologists supply theoretical comprehension. This tension lies inside the text, not between the text and the analyst's model. The text states both a downstream theory of ideas and an explicit party-agency loop (L12), and gives no rule for how they relate. Because Union's maturation depends partly on L12, the text's own model makes its 'inevitable' outcome contingent on conscious agency. This supports the order-one finding that the inevitability claim outruns its premises.
- ****：（无）


### 分析者延伸（非原文内容，与上文严格分开）

| 要点 | 判定依据 |
|---|---|
| Mapped onto system-dynamics archetypes, the model contains 'Fixes that Fail' (L3 plus L4), 'Limits to Growth' if the finite world market is added as a cap on L1/L2, and 'Success to the Successful' (L5, concentration). Adding a market-saturation constraint would make the text's claim of escalating crises follow from the structure instead of resting on assertion. | Analyst reconstruction using standard systems archetypes (Senge/Meadows) applied to R1 to R5. |
| The Union–Wage–Precarity loop (L8) resembles the predator–prey wage-share/employment cycle formalised by Goodwin (1967). That model produces endogenous oscillation instead of monotonic immiseration, so oscillation is a candidate replacement for the text's one-way wage trend. | External knowledge of Goodwin's growth-cycle model. |
| If L8 and reforms dominate for organised sections, the expected outcome is a stratified working class rather than a homogeneous one. Engels's later remarks on a privileged 'labour aristocracy' in England, and the twentieth-century growth of a salaried 'new middle class', can be read as historical cases of this dominance. Neither appears in the supplied text. | External historical knowledge; links to the order-one tests on P2/P6. |
| For the transition, add a stock of 'administrative/party apparatus interest' that is fed by the centralisation measures (points 5 to 7) and feeds back to resist L11. Whether L11 or this entrenchment loop wins then becomes an empirical question, which the order-one test on P13 addresses. The Party variable that the text itself supplies (R19 to R21) is a natural seed for this stock, but the text never treats the party as having interests of its own. | Analyst reconstruction. The entrenchment variable is absent from the text and is motivated by the gap about centralised State power. |
| Model revolutionary onset as a threshold or cascade process (e.g. Granovetter-style threshold models), with Defection, Party and Union as joint triggers. That would turn the text's 'decisive hour' into a tipping condition with explicit parameters, and it would let the 'common ruin' branch arise when the threshold is not reached. | External modelling knowledge; operationalises R11, R18 and L12. |
| The internal tension between R14 (ideas downstream) and R19 to R21 (party theory as a causal input to Union) is the problem that later Marxist debates took up. Gramsci's theory of hegemony and of the role of intellectuals gives ideas and organised consciousness a semi-autonomous causal role, in effect taking the text's party-agency loop seriously as a structural variable. | External intellectual-history knowledge. The comparison is the analyst's; the two rules themselves are in the text. |


_本阶共 2 个版本，以上为最终版。_


## 三阶 · 学习理性

> 固定：元规则（更新机制、损失函数）　｜　开放：规则与模型本身
>
> 哪些规则应当由数据与误差来修订？怎样设计持续学习的闭环？


> **原文在场判定：◐ 隐性**　The text never states an explicit learning loop for its own theory. It does not discuss its own uncertainty, it does not revise the theory in response to error, and it names no conditions under which it would be wrong. It describes its conclusions as expressing 'actual relations' (Section II). It says Communists have the advantage of understanding 'the ultimate general results' (Section II), and it calls the outcome 'inevitable' (end of Section I). There is still locatable material from which actor-level learning and rule adaptation can be rebuilt. (1) Section I: workers' organisation is repeatedly 'upset' and re-forms 'stronger'. The measure of success shifts from the immediate result to the 'ever-expanding union', and the target moves in stages from machines to class and political struggle. (2) Section II: the transitional measures depend on context ('different in different countries'). They are expected to 'appear economically insufficient and untenable' and then to 'outstrip themselves'. This is escalation in the course of the movement, triggered by apparent shortfall. (3) Section III judges rival doctrines by whether they keep pace with changing conditions. Utopian systems lose value as the struggle develops. Disciples 'hold fast' to outdated views. Petty-bourgeois socialism collapses when 'stubborn historical facts' disperse its self-deception. German 'True' Socialism imported French ideas without the French conditions behind them. (4) Section IV gives conditional, country-specific alliance rules under a fixed guardrail. The learning shown is learning by actors inside the narrated history, plus a critique of other doctrines for failing to update. The text never applies this kind of learning to its own model.
>
> - “But it ever rises up again, stronger, firmer, mightier.”
> - “not in the immediate result”
> - “different in different countries”
> - “which appear economically insufficient and untenable”
> - “bears an inverse relation to historical development”
> - “They hold fast by the original views of their masters”
> - “when stubborn historical facts had dispersed”

- **本阶结论**：Order three is implicit and thin in the Manifesto. The text has no loop for revising its own theory against prediction error. It treats the class-conditioned origin of its own conclusions as validating them ('merely express... actual relations'), calls the outcome 'inevitable', and states no failure conditions. What it does contain is learning by actors and adaptation of rules. Workers' organisation regroups 'stronger' after setbacks, and the measure of success shifts from immediate victories to the growth of union. The strategic target moves from machines to class and political struggle. The transitional measures are expected to look 'insufficient' and then to 'outstrip themselves', and they vary by country. Alliance rules depend on whether a given bourgeoisie 'acts in a revolutionary way'. Section III judges rival doctrines by whether they keep pace with changing conditions, which in modern terms means overfitting among the utopian disciples and distribution shift in German 'True' Socialism. The text never applies that test to itself, so its tactical rules stay open to revision while its theory, its forecasts and its goal stay closed.

##### 文本在本阶的运作强度

- **得分**：0.20
- **说明**：This matches the order-zero profile (implicit, 0.2). The text contains locatable material on four things: - actors regrouping after setbacks - country-specific adaptation of rules - measures that escalate when they appear insufficient - rival doctrines losing value as conditions change The text itself runs no learning loop. It quantifies no uncertainty, defines no error metric and gives no update conditions for its own model. It also explicitly rejects experiments.

##### 原文证据

| 引文 | 位置 | 支撑 |
|---|---|---|
| But it ever rises up again, stronger, firmer, mightier. | Section I, paragraph on 'organisation of the proletarians into a class' | Actor-level ratchet: organisation regroups after being 'upset' by competition among workers (update rule 1). |
| Now and then the workers are victorious, but only for a time. | Section I, paragraph beginning 'Now and then the workers are victorious' | The text acknowledges noisy, temporary outcomes, which is the trigger for re-weighting the objective. |
| The real fruit of their battles lies, not in the immediate result | Section I, same paragraph | The success criterion shifts from the immediate result to the growth of union, i.e. the objective is re-weighted under delayed feedback. |
| They direct their attacks not against the bourgeois conditions of production | Section I, paragraph on the early stages of the proletariat | The early strategic target was wrong and is later replaced as the movement develops (update rule 2). |
| These measures will of course be different in different countries. | Section II, before the 10-point programme | The programme is context-dependent, a template to be adapted per country (uncertain element; adaptive policy 2). |
| which appear economically insufficient and untenable | Section II, paragraph on 'despotic inroads' | The text admits in advance that the first measures will look inadequate. |
| outstrip themselves, necessitate further inroads upon the old social order | Section II, same paragraph | The measures are revised by escalation 'in the course of the movement' (update rule 3). |
| they fight with the bourgeoisie whenever it acts in a revolutionary way | Section IV, paragraph on Germany | The alliance rule is conditional on observed conduct (update rule 5; adaptive policy 1). |
| bears an inverse relation to historical development | Section III.3, Critical-Utopian Socialism | Rival doctrines are re-valued as conditions develop (update rule 6). |
| They hold fast by the original views of their masters | Section III.3, same paragraph | The text diagnoses overfitting in other doctrines (learning risk), and only in others. |
| French social conditions had not immigrated along with them | Section III.1.C, German or 'True' Socialism | The text diagnoses distribution shift when ideas are transferred without their conditions (learning risk). |
| when stubborn historical facts had dispersed all intoxicating effects | Section III.1.B, end of Petty-Bourgeois Socialism | Historical outcomes falsify a rival doctrine. This standard of correction is applied only to others. |
| by small experiments, necessarily doomed to failure | Section III.3, on utopian methods | The text explicitly rejects small-scale experiments, so the experiments field is empty. |
| They merely express, in general terms, actual relations | Section II, paragraph on 'theoretical conclusions of the Communists' | The text applies class-conditioning to itself, but as validation and not as a reason to revise (text_self_revision). |
| the advantage of clearly understanding the line of march | Section II, paragraph on Communists as 'most advanced' section | The text claims privileged knowledge of 'the ultimate general results', which closes the theory to learning from error. |
| Its fall and the victory of the proletariat are equally inevitable. | End of Section I | The model's outcome is fixed as certain, with no stated failure condition. |
| or in the common ruin of the contending classes | Section I, second paragraph | A second possible outcome is acknowledged and then dropped. This is the unresolved structural uncertainty. |
| will be but the prelude to an immediately following proletarian revolution | Section IV, paragraph on Germany | This is the only forecast with a time horizon (F1). |
| they club together in order to keep up the rate of wages | Section I, paragraph on trades unions | The text records counter-evidence that is never fed back into the immiseration rule. |

##### 缺口与盲区

- None of the text's own predictions (polarisation, pauperisation, escalating crises, the German sequence) comes with an error metric or a failure condition.
- The text records counter-evidence itself but never uses it as a signal to revise the model. This includes union wage-keeping, the ten-hours' bill, recovery from crises through new markets, and a petty bourgeoisie that keeps 'ever renewing itself'.
- Adaptation of the transitional measures per country is declared but no procedure for it is given.
- Experiments are rejected without any substitute way to learn before large-scale, irreversible 'despotic inroads'.
- The criterion the text uses on rivals (does a doctrine keep pace with changing conditions?) is applied asymmetrically and never to the Manifesto itself.
- After the revolution there is no institutional channel for feedback, i.e. no account of how the centralised State would detect and correct its own errors.
- Nothing indicates which branch of the fork between 'common ruin' and 'revolutionary re-constitution' is unfolding.
- The text gives Party agitation an explicit causal role (order-two L12), but it offers no signal for judging whether that agitation is working. It also does not say what follows if agitation fails to unify the movement.

- **修订说明**：Changes made in response to the order-four directive (minor): (1) Analyst extension 4 now states explicitly that 'to increase the total of productive forces as rapidly as possible' is the text's instrumental, transitional goal. It adds the text's final criterion, 'the free development of each is the condition for the free development of all', as a co-equal success criterion. It flags the choice of loss function (and who defines it) as a goal question for order four, and notes the Goodhart risk of scoring the means alone. Reason: the earlier design quietly assumed a goal that order four questions. (2) In text_self_revision, 'It rules itself out of revision' is replaced. The text applies class-conditioning to its own conclusions ('merely express... actual relations'), but it treats that self-placement as validating rather than as a reason to revise. The same wording now appears in summary. Reason: this matches the corrected 'asymmetric self-application' finding in orders zero and one.  Changes made to stay consistent with the revised upstream orders: (3) Order two now makes the Party agency loop (L12) explicit. Accordingly, I added a gap (no signal for whether agitation works), a new analyst extension (a monitoring signal for that loop), and a note in text_self_revision. The text presents Party knowledge of 'the ultimate general results' as settled, which closes the theory further. (4) The method for escalating the transitional measures now reads 'triggered by apparent shortfall' rather than real shortfall, because the text says the measures 'appear' insufficient.  Other changes: (5) Added the evidence array the schema requires, with located quotes. The previous version lacked it. (6) Shortened the presence quotes to 60 characters or fewer.  Unchanged: presence level (implicit), text_engagement (0.2), uncertain elements, predictions, signals, the remaining update rules, adaptive policies, the empty experiments array, learning risks, and all other analyst extensions.

##### 待学习对象

| 对象 | 层级 | 当前信念 | 不确定原因 |
|---|---|---|---|
| Which concrete transitional measures to apply in a given country | 规则 | The 10-point list 'will be pretty generally applicable' in 'the most advanced countries', but the measures 'will of course be different in different countries'. | The text hedges the list itself ('pretty generally') and leaves fitting it to national conditions open. No criterion is given for how to adapt it. |
| Adequacy of the first post-revolutionary measures | 规则 | At first they 'appear economically insufficient and untenable', but 'in the course of the movement, outstrip themselves, necessitate further inroads'. | The text admits the initial measures will look inadequate. It leaves their later form to the course of the movement, not to a plan fixed in advance. |
| Which party to ally with in each country | 规则 | France: the Social-Democrats. Switzerland: the Radicals, despite their 'antagonistic elements'. Poland: the agrarian-revolution party. Germany: the bourgeoisie 'whenever it acts in a revolutionary way'. | The German rule is explicitly conditional on how the bourgeoisie behaves, and the Swiss alliance is made with a party the text itself calls internally divided. Each alliance depends on observed conduct. |
| How strong workers' organisation is relative to competition among workers | 参数 | Organisation 'is continually being upset again by the competition between the workers themselves. But it ever rises up again, stronger'. | The text concedes repeated setbacks and says victories last 'only for a time'. The net rate of growth is asserted, never measured. |
| Which way class struggle ends | 模型结构 | The Section I conclusion: 'Its fall and the victory of the proletariat are equally inevitable.' | The opening of the same section allows a second outcome, 'the common ruin of the contending classes'. The text holds both and never says what decides between them. |
| Timing and sequence of the German revolution | 模型结构 | The German bourgeois revolution 'will be but the prelude to an immediately following proletarian revolution'. | The forecast rests on Germany's 'more advanced conditions' and 'more developed proletariat', a comparative premise the text does not check. It is the only prediction in the text with a time horizon. |

##### 可检验预测

| 编号 | 预测 | 指标 | 时间尺度 |
|---|---|---|---|
| F1 | The German bourgeois revolution will be immediately followed by a proletarian revolution (Section IV). | Not specified in the text. The nearest textual indicator is whether 'the fight against the bourgeoisie itself' begins 'immediately' 'after the fall of the reactionary classes in Germany'. | 'Immediately following' a bourgeois revolution that Germany is 'on the eve of' (stated in 1847–48). |
| F2 | Commercial crises will return periodically, 'each time more threateningly', and the remedies will pave the way for 'more extensive and more destructive crises' (Section I). | Not specified. The text's indicator is qualitative: destruction of products and of 'previously created productive forces'. | Not specified ('periodical return'). |
| F3 | The lower middle strata 'sink gradually into the proletariat', and society splits 'more and more' into two camps (Section I). | Not specified. The text implies one: small tradespeople, handicraftsmen and peasants shrinking as independent strata. | Not specified ('gradually', 'more and more'). |
| F4 | The modern labourer becomes a pauper, and 'pauperism develops more rapidly than population and wealth' (Section I). | The text names the comparison (growth of pauperism against growth of population and wealth) but gives no data or measure. | Not specified. |
| F5 | National differences and antagonisms are 'daily more and more vanishing', and proletarian supremacy 'will cause them to vanish still faster' (Section II). | Not specified. | Not specified ('daily'). |

##### 反馈信号

| 信号 | 来源 | 频率 |
|---|---|---|
| Periodic commercial crises of over-production, read as putting 'on its trial... the existence of the entire bourgeois society' | The observed history of industry and commerce ('It is enough to mention the commercial crises') | Periodic ('by their periodical return'). No interval given. |
| Growth of workers' combinations (trades unions, permanent associations) and their re-formation after setbacks | The workers' movement as described in Section I | Continuous and episodic ('Here and there the contest breaks out into riots') |
| Legislative wins extracted through divisions within the bourgeoisie, e.g. 'the ten-hours’ bill in England' | Legislation | Episodic |
| Defection of a section of the ruling class, especially 'bourgeois ideologists', to the proletariat, read as a sign that 'the class struggle nears the decisive hour' | Behaviour of the ruling class | Late-stage, event-driven |
| Whether the bourgeoisie in a given country 'acts in a revolutionary way', which determines whether the Communists ally with it | Political conduct of national bourgeoisies (Section IV) | Event-driven, per country |
| Collapse of a doctrine's practical value when 'stubborn historical facts' contradict it, as with petty-bourgeois socialism | Historical outcomes measured against rival socialist doctrines (Section III) | Long-run |

##### 更新规则（元规则）

| 触发条件 | 更新对象 | 方法 |
|---|---|---|
| Setbacks: victories last 'only for a time', and organisation is 'upset again by the competition between the workers themselves' | The workers' objective and organisation (rule level, for actors): success is judged by the growth of union, not by 'the immediate result', and organisation re-forms 'stronger, firmer, mightier' | Actor-level re-weighting of the objective plus repeated regrouping. The text describes a ratchet; calling it 'learning' is the analyst's reading. |
| Early struggles aimed at the wrong target ('the instruments of production themselves' or 'the enemies of their enemies'), whose victories are 'a victory for the bourgeoisie' | Strategic target (rule): from machines and local masters to class collisions, 'one national struggle between classes', and political struggle | Rule replacement across developmental stages, driven by concentration, communications and political education. The text describes the stages, not an explicit error signal. |
| The initial transitional measures 'appear economically insufficient and untenable' | The set of measures (rule): further 'inroads upon the old social order' | Escalation in the course of the movement, triggered by apparent shortfall: the measures 'outstrip themselves'. |
| The national context differs from that of 'the most advanced countries' | Content of the transitional programme (rule) | Country-specific adaptation of the template ('different in different countries'), with no stated procedure. |
| A change in the national bourgeoisie's behaviour: first it 'acts in a revolutionary way', then comes 'the fall of the reactionary classes in Germany' | Alliance rule: switch from fighting alongside the bourgeoisie to fighting 'the bourgeoisie itself' 'immediately' | A conditional rule switch keyed to the observed stage and conduct. |
| Development of the real class struggle (as it 'takes definite shape') | The value assigned to a doctrine, e.g. Critical-Utopian systems 'lose all practical value and all theoretical justification' | Doctrines are re-evaluated against how far historical conditions have developed ('inverse relation'). The text applies this only to rival doctrines, never to the Manifesto itself. |

##### 自适应策略

| 策略 | 调整依据 | 护栏 |
|---|---|---|
| Country-specific alliances: Social-Democrats in France, Radicals in Switzerland, the agrarian-revolution party in Poland, the revolutionary bourgeoisie in Germany | The local stage of development and the observed conduct of each party (e.g. the bourgeoisie 'whenever it acts in a revolutionary way') | 'they never cease, for a single instant, to instil into the working class the clearest possible recognition of the hostile antagonism between bourgeoisie and proletariat'. They also reserve 'the right to take up a critical position in regard to phrases and illusions'. |
| A transitional programme adapted per country, with the 10 points as a template for 'the most advanced countries' | National conditions, and how the measures play out 'in the course of the movement' | The property question is always brought 'to the front, as the leading question in each... no matter what its degree of development at the time'. |
| Fight for immediate aims while representing the movement's future | The 'momentary interests of the working class' in each struggle | 'in the movement of the present, they also represent and take care of the future of that movement'; they 'always and everywhere represent the interests of the movement as a whole'. |

##### 主动实验

_（无）_

- **文本自身的可修正性**：The text has very little capacity to revise itself.  (1) Its self-placement validates rather than exempts. The text applies its materialist account of ideas to its own conclusions, which 'merely express, in general terms, actual relations springing from an existing class struggle'. But it treats that class-conditioned origin as a guarantee of truth rather than as a possible source of distortion and a reason to revise. It reinforces this by claiming that Communists have 'the advantage of clearly understanding the line of march... and the ultimate general results' and that the outcome is 'inevitable'. So the theory is not exempted from conditioning. It is privileged by it, and that closes it to learning from error.  (2) It records counter-evidence but does not take it in. The text itself reports four things: - unions 'keep up the rate of wages' - the ten-hours' bill was won - the bourgeoisie overcomes crises by conquering new markets - a petty bourgeoisie keeps 'ever renewing itself', and 'common ruin' is a possible outcome None of these feeds back into the claims of immiseration or inevitability, as order one already noted.  (3) No prediction states the conditions under which it would fail. Only the German prediction has a time horizon ('immediately following'), and even that says nothing about what follows if it fails.  (4) Its standard for updating is asymmetric. It praises responsiveness to changing conditions and condemns others for failing to update: - disciples who 'hold fast by the original views of their masters' - petty-bourgeois socialism undone by 'stubborn historical facts' - German literati who 'forgot' that French conditions 'had not immigrated' It never applies this standard to itself.  (5) It explicitly rejects small-scale experiments as a way to learn ('small experiments, necessarily doomed to failure').  (6) The agency channel it names is not open to correction either. Party agitation is a causal input (order-two L12), but the text gives no way to tell whether that agitation is succeeding, and the Party's grasp of the line of march is presented as settled.  The one structural opening is the practical programme. Measures are expected to look 'insufficient' and then to change, they vary by country, and the critical position towards allies is reserved. Here the rules are left open while the theory and the goal stay fixed. The prefaces and notes of the 1888 edition, where later self-revisions appear, are not in the supplied text.

##### 学习风险

| 风险 | 说明 |
|---|---|
| 过拟合 | This is the text's own diagnosis of its rivals: disciples of the utopians 'hold fast by the original views of their masters, in opposition to the progressive historical development'. In other words, a model fitted to early conditions is kept after those conditions changed. The same risk applies to the Manifesto's 1847 generalisations (two-camp polarisation, wage = subsistence), but the text does not turn the diagnosis on itself. |
| 分布漂移 | Stated explicitly in the text: French socialist literature was transplanted to Germany, 'only forgetting... French social conditions had not immigrated along with them', so it 'lost all its immediate practical significance'. The text's own transfer of English and French patterns to its German forecast (F1) relies on a comparative premise ('more advanced conditions') that it does not check. |
| 反馈延迟 | The text separates immediate results from delayed payoff. Workers are 'victorious, but only for a time', while 'the real fruit' is the slowly accumulating union. Long, variable delays make it hard to tell a real setback from a temporary one. Without a stated horizon, an unrealised forecast can always be read as 'not yet'. |
| 探索不足 | The text rules out experimentation. Utopian 'small experiments' are 'necessarily doomed to failure', and 'phalansteres' or 'Home Colonies' are 'castles in the air'. Its alternative is historical action at full scale, which offers no small, reversible way to learn before the 'despotic inroads'. |
| 数据偏差 | The evidence base is selective. The universal thesis rests on European cases (Rome, the Middle Ages). The trend claims rest on 1840s factory conditions in England and on the Continent, with no systematic data (see the order-one critique). Any update driven by such signals would inherit this bias. |
| 古德哈特定律 | The text names an instrumental target for the transition, 'to increase the total of productive forces as rapidly as possible', alongside a final end, the association 'in which the free development of each is the condition for the free development of all'. It gives no account of how progress on the end is to be checked. A movement steering by the measurable target alone could optimise the means at the expense of the end. Which of the two should serve as the loss function is routed to order four. |


### 分析者延伸（非原文内容，与上文严格分开）

| 要点 | 判定依据 |
|---|---|
| The authors did revise later, outside the supplied text. - The 1872 German preface keeps the general principles but says the Section II programme has 'in some details been antiquated'. Citing the Paris Commune, it adds that 'the working class cannot simply lay hold of the ready-made State machinery'. - In his 1895 introduction to Marx's Class Struggles in France, Engels wrote that history had proved them wrong about how close revolution was in 1848. In both cases the core theory and the goal stayed fixed while the practical rules and the timing estimates were revised. This is the same split this order finds inside the text. | External bibliographic knowledge. These prefaces are not in the supplied text and are not used as evidence above. |
| Proposed learning loop: - Turn F2–F5 into tracked indicators: real wages against a subsistence basket, pauper rates per capita, occupational shares of intermediate strata, and output losses in crises. - Treat 'inevitability' as a prior probability on the 'revolutionary re-constitution' branch, set against 'common ruin' or 'stabilisation'. - Update that prior each decade on the indicators. - Pre-register which readings would count against the immiseration and polarisation rules. | Analyst design built on order-one tests T1–T4 and on the two-outcome structure in the text's opening paragraph. |
| Bring the text's own counter-loop (Union → Wage → Precarity, order-two L8) into the learning loop as a competing hypothesis. If organised sections gain lasting improvements in wages and hours, revise two rules: 'victories only for a time' and radicalisation driven by precarity. Do not explain such gains away as temporary. | Analyst reconstruction from the text's 'keep up the rate of wages' and 'ten-hours’ bill', together with order-two L8. |
| Make the transitional measures learnable: - Stage the 10 points as reversible steps. - State success criteria for each step and review them by country. - Keep the text's escalation rule ('outstrip themselves'), but add the error signal and the rollback option the text lacks. The choice of success metric needs care, because it matters which goal counts as the loss function: - 'to increase the total of productive forces as rapidly as possible' is stated in the text as an instrumental, transitional goal. - The text's final criterion is the association 'in which the free development of each is the condition for the free development of all'. A design that scores only the growth of productive forces would optimise the means and risk Goodhart-style drift away from the end. The final criterion should therefore count as a co-equal success criterion, operationalised for example through indicators of personal autonomy, working time, and freedom from subjugation of labour. Which of these the loss function should be, and who defines it, is a goal question routed to order four. At this order it is only flagged and kept fixed. | Analyst design. It answers the gaps on 'despotic inroads' and on the rejection of experiments. The two goals are both quoted from Section II of the text. The order-four directive asked that the choice of metric not be assumed at this order. |
| Apply the text's own Section III criteria reflexively to the Manifesto as a future 'school'. The criteria are: a doctrine's value stands in inverse relation to development; disciples hold fast to the masters' views; ideas get transferred without their conditions. Applied this way, the critique of rivals becomes a meta-rule for revising the text itself. Whether the goal itself (abolition of classes, 'association') should be revisable belongs to order four and is kept fixed here. | Analyst reconstruction from the Section III passages quoted in evidence. Questions about the goal are routed to order four, as the stage rules require. |
| Section IV's alliance rule, conditional on how the bourgeoisie behaves, can be read as something like a contextual-bandit tactic with a hard constraint: always 'instil' recognition of antagonism and keep the property question to the front. A genuine learning version would record the outcomes of alliances by country (1848 France, Germany, Poland) and update the conditions for alliance accordingly. | Analyst framing using external decision-theory concepts and external knowledge of the 1848 revolutions. |
| Add a monitoring signal for the agency loop the text itself states (Party → Union, order-two R19–R21, L12). Examples are the degree of cross-local and cross-national coordination, and whether movements actually make the property question 'the leading question'. The weak-agency scenario in order two would then become detectable, instead of being absorbed into the claim of 'inevitability'. | Analyst design built on the revised order-two model, which added the Party and PropFocus variables from Sections II and IV. |


_本阶共 2 个版本，以上为最终版。_


## 四阶 · 反身理性

> 固定：仅“可修订”这一能力　｜　开放：目标、框架、观察者
>
> 为什么优化这个目标？谁定义了问题？观察者如何塑造了对象？本分析自身有何偏差？


> **原文在场判定：● 显性**　The text itself asks who defines concepts and goals, and it explicitly links ideas to the observer's class position. Section II takes the opponents' vocabulary and traces each term back to class standpoint: 'freedom', 'individual', 'culture', 'law' and 'eternal truths'. It states a general rule about ideas ('ruling ideas... of its ruling class'). It accuses opponents of turning historical forms into 'eternal laws of nature and of reason', and of being 'forbidden' to see their own property as historical. Section III classifies every rival socialism by the class position of its authors. Feudal Socialism comes from the aristocracies' 'historical position'. The German literati represent 'the requirements of truth' instead of 'true requirements'. The end of Section I describes bourgeois ideologists who 'comprehend theoretically the historical movement as a whole'. The text also turns this analysis on itself: its conclusions 'merely express... actual relations springing from an existing class struggle'. It knows it is a performative act ('meet this nursery tale... with a Manifesto'; 'instil into the working class the clearest possible recognition'). The reflexivity is asymmetric. Class-conditioning discredits the opponents' ideas but validates the authors' ideas. The goal and the 'inevitable' outcome are never opened to revision.
>
> - “Your very ideas are but the outgrowth of the conditions”
> - “by “individual” you mean no other person than the bourgeois”
> - “The ruling ideas of each age have ever been the ideas”
> - “transform into eternal laws of nature and of reason”
> - “actual relations springing from an existing class struggle”
> - “not true requirements, but the requirements of truth”
> - “meet this nursery tale of the Spectre of Communism”

- **本阶结论**：At the text layer, order four is explicit but asymmetric. The Manifesto practises ideology critique and standpoint analysis systematically. It asks who defines 'freedom' and 'individuality', and it unmasks 'eternal truths' as historical class forms. It sorts every rival socialism by the position of its authors, and it knows its own publication is an intervention meant to shape class consciousness. It applies the same materialism to itself, but treats its own conditioning as a source of truth. The criterion separating its own case from the opponents' is never stated. Its goals are fixed: abolishing bourgeois property and classes, the 'association' and the 'inevitable' fall. At the method layer, the text's objective function has three tiers: proletarian conquest of power, maximal growth of productive forces during the transition, and the 'free development of each' as the end. The definitional power over these goals lies with a party that claims a theoretical advantage. Its legitimacy is pinned partly on 'the immense majority' and on winning 'the battle of democracy', and the text states no procedure for that majority to revise the goal. The audit of orders 0–3 finds that the round-1 directives were implemented without introducing substantive new errors. Remaining issues are cosmetic or are labelled limits of the analyst's own lens, so the analysis has converged.

##### 文本在本阶的运作强度

- **得分**：0.60
- **说明**：This matches the order-zero profile (explicit, 0.6). Ideology critique and the class-standpoint taxonomy are central to Sections II–III, and self-application and performative awareness are present. The score falls short of a high value because the reflexivity is used against opponents and only affirmatively on the self. The goals, the framework's inevitability claim and the party's own position as observer are never made revisable.

##### 原文证据

| 引文 | 位置 | 支撑 |
|---|---|---|
| Your very ideas are but the outgrowth of the conditions of your bourgeois production | Section II, reply to objections about freedom, culture and law | Explicit ideology critique: the opponents' concepts are tied to their class position. |
| by “individual” you mean no other person than the bourgeois | Section II, individuality paragraph | The text contests who defines a key concept (definitional power). |
| transform into eternal laws of nature and of reason | Section II, 'selfish misconception' paragraph | The text reveals naturalisation of historical forms, i.e. observer bias, in its opponents. |
| forbidden to admit in the case of your own bourgeois form of property | Section II, same paragraph | The text diagnoses a blind spot about one's own position. This is the reflexive move it does not apply symmetrically to itself. |
| The ruling ideas of each age have ever been the ideas of its ruling class. | Section II, ideas and material conditions | A general rule tying the production of ideas to power. |
| actual relations springing from an existing class struggle | Section II, theoretical conclusions of the Communists | Self-application: the text's own conclusions are class-conditioned, but treated as validation rather than possible distortion. |
| the advantage of clearly understanding the line of march | Section II, Communists vs. the proletariat | The text claims epistemic privilege for its own observer position. |
| no interests separate and apart from those of the proletariat as a whole | Section II, opening | The party claims identity with its constituency, which shuts down reflection on the party as an interested observer. |
| comprehending theoretically the historical movement as a whole | Section I, defection of bourgeois ideologists | The text grants theoretical insight to a defecting group. Reading this as the authors' self-location is an analyst inference. |
| Owing to their historical position, it became the vocation of the aristocracies | Section III.1.A, Feudal Socialism | Rival doctrines are classified by the class position of their authors. |
| not true requirements, but the requirements of truth | Section III.1.C, German 'True' Socialism | The text criticises doctrines that abstract from class standpoint into 'Man in general'. |
| meet this nursery tale of the Spectre of Communism with a Manifesto | Preamble | Performative awareness: the text is an act of self-definition against the definitions imposed by the Powers. |
| instil into the working class the clearest possible recognition | Section IV, German paragraph | The text knows that theory and agitation shape the class consciousness they describe (observer effect). |
| not deserving of serious examination | Section II, religious/philosophical charges | The limit of reflexivity: ideological objections are dismissed instead of being used to audit the self. |
| to increase the total of productive forces as rapidly as possible | Section II, before the 10-point programme | The instrumental objective of the transition. |
| the free development of each is the condition for the free development of all | Section II, closing sentence | The final objective, which is never operationalised. |
| to win the battle of democracy | Section II, first step of the revolution | A democratic source of legitimacy stated alongside the theoretical-privilege source. |
| despotic inroads on the rights of property | Section II, transitional measures | An explicit trade-off accepted in pursuit of the goal. |

##### 缺口与盲区

- The text states no criterion for why its own class-conditioned ideas reveal truth while the opponents' distort it.
- The goal (abolition of classes, 'association') and the inevitability of the outcome are never treated as revisable.
- The party is never treated as an observer whose position, organisation or future control of the centralised State might bias its views.
- Women, peasants, colonised 'barbarian' nations and the 'dangerous class' are defined by the text and do not speak in it, and their possible self-definitions are not considered.
- No procedure is given for the 'immense majority' to define or contest the goal after the 'battle of democracy' is won.
- Nature appears only as an object of 'subjection' and is never a stakeholder or a constraint on the productive-forces objective.
- The text does not reflect on the risk that its own performative agitation could fail, misfire, or produce the 'common ruin' branch.

- **修订说明**：Round 2 audit. All round-1 directives were verified as implemented. (1) Order 2 added Party and PropFocus, R19–R21 marked 原文明示, and loop L12. It moved the 'ideas → Union' item out of the extensions, reworded the R14 tension as internal to the text, and added the weak-agency scenario. (2) Order 0 corrected the o4 rationale on author self-location and on privilege versus exemption. (3) Order 1 deleted the age/sex item, adopted 'asymmetric self-application', added '(external standard)' labels and added the T5 caveat. (4) Order 3 separated instrumental from final goals, routed the choice of loss function to order four, and fixed the self-revision wording. Spot-checking the new quotations against the source found them accurate, and no new substantive problems were introduced. The one remaining artifact is a stray empty key ("": "") at the end of order 2. It is cosmetic and affects no analytic content, so no directive is issued. Converged.
- **文本自身的反身内容**：The text is explicitly reflexive towards others and affirmatively reflexive towards itself. (a) It contests who defines the key terms: freedom as 'free selling and buying', the 'individual' as the bourgeois, and culture as 'a mere training to act as a machine'. (b) It diagnoses naturalisation, saying opponents turn historical forms into 'eternal laws of nature and of reason' and are 'forbidden to admit' the same about their own property. (c) It classifies every rival socialism by its authors' class position (Section III). (d) It locates insight in defecting bourgeois ideologists who comprehend 'the historical movement as a whole'. (e) It applies materialism to its own conclusions ('actual relations springing from an existing class struggle'). (f) It knows it is an intervention that shapes its object ('instil... the clearest possible recognition'; the Manifesto as the answer to the 'nursery tale'). It does not reflect on its own goal, on the party as an interested observer, or on how its framework might distort. Self-application confers privilege rather than auditing the self, and ideological objections are declared 'not deserving of serious examination'.
- **隐含目标**：The text states a three-tier objective. (1) Immediate: 'formation of the proletariat into a class, overthrow of the bourgeois supremacy, conquest of political power by the proletariat', summed up as 'Abolition of private property', precisely 'bourgeois property'. (2) Transitional: to 'centralise all instruments of production in the hands of the State' and 'to increase the total of productive forces as rapidly as possible', accepting 'despotic inroads on the rights of property'. (3) Final: abolish classes, so that public power loses its 'political character', and set up 'an association, in which the free development of each is the condition for the free development of all'. The subject who optimises is the proletariat as represented by the Communists, who have 'the advantage of clearly understanding the line of march'. In the prior analysis, orders one and three in practice optimised an analyst-chosen meta-objective: empirical testability and capacity for error-correction.
- **目标批判**：(1) Who chose it: the goal is set by a party that claims identity with the proletariat ('no interests separate and apart'). It grounds its authority in theoretical insight rather than in any stated procedure of consent. The 'immense majority' is invoked even though the text itself treats peasant majorities as non-revolutionary. (2) The means may crowd out the end. The only operational target, maximal growth of productive forces through State centralisation, can be measured. The final end, 'free development of each', is never defined, so the transition can optimise the proxy (Goodhart). (3) The one-dimensional class lens makes other dimensions of domination derivative. Gender oppression is reduced to women as 'instruments of production', national oppression to class exploitation, and nature to an object of 'subjection'. Harms that do not dissolve with capital have no place in the objective. (4) The goal and the 'inevitable' outcome are exempted from the very historicisation the text applies to bourgeois 'eternal truths'. By the text's own standard, its goal is the product of an 1847 class constellation and should be revisable. (5) The text accepts the costs ('despotic inroads', 'forcible overthrow') with no account of irreversibility or of the 'common ruin' branch it admits at the start.

##### 替代目标

| 目标 | 受益/受损者 | 向下改写 |
|---|---|---|
| Make the 'free development of each' the primary, operationalised objective (autonomy, working time, freedom from subjugation of labour, civil liberties), with productive-forces growth strictly instrumental. | Benefits individual workers and dissenters inside the movement, women, and minorities. Costs the speed of centralisation and the discretion of a transitional State. | Order 1: P13 (withering of political power) and the 10-point programme would need an argument that each measure advances autonomy. A12's definitional shortcut fails. Order 2: a State/apparatus interest stock becomes necessary, and L10 (runaway inroads) becomes a risk loop rather than a virtue. Order 3: the loss function becomes multi-criteria. 'Despotic inroads' need reversibility and monitoring, and the Goodhart risk becomes the central learning problem. |
| Material security and rising living standards for wage-earners through organisation and legislation (the reformist objective the text calls 'bourgeois Socialism'). | Benefits organised workers in the near term and their families. Costs the revolutionary project and possibly unorganised or colonial labour. | Order 1: P4, P5 and A2 become the central testable claims, and the text's own evidence (unions 'keep up the rate of wages', the ten-hours' bill) becomes the main data rather than an anomaly. Order 2: L8 (Union → Wage → Precarity) changes from a 'containment' counter-loop into the success loop. Order 3: wage, hours and poverty indicators become the primary signals, and gradual experimentation becomes feasible. |
| Democratic self-determination by the actual majority, including peasants and petty bourgeoisie, as the source of legitimacy for any goal. | Benefits peasants, artisans, the 'lower middle class' and dissenting workers. Costs vanguard discretion. | Order 1: P14 ('immense majority') must be tested against census data, and the France counter-case becomes decisive. Order 2: MidStrata and peasants become agents with their own loops rather than sinking stocks. Order 3: the fixed guardrail (always bring the property question 'to the front') becomes something to revise according to what majorities actually want. |
| Minimise the risk of 'common ruin' and of irreversible catastrophe during the transition. | Benefits everyone exposed to civil war, famine or collapse, especially the poorest. Costs speed of transformation. | Order 1: A5's 'equally inevitable' becomes the critical failure point. Order 2: the R18 'common ruin' attractor moves from a footnote to a central scenario, with threshold analysis. Order 3: staged, reversible measures and early-warning signals become mandatory, and the text's rejection of small experiments is reversed. |
| Treat the relation to nature and to non-European peoples as constraints, not objects: sustainable and non-hierarchical development. | Benefits colonised and rural populations, future generations and ecosystems. Costs the speed of growth in productive forces. | Order 1: the 'civilising' and 'idiocy of rural life' premises would need defending. Order 2: the finite globe becomes a real cap on L1, L2 and L4, as the order-two extension already suggests. Order 3: growth of productive forces can no longer serve as the transitional metric. |

##### 利益相关者

| 群体 | 声音 | 利益与视角 |
|---|---|---|
| Communists / the authors' party | 主导 | Authors the text, defines the goal and claims the theoretical advantage. Wants unity of the movement under the property question and recognition as the 'most advanced and resolute section'. |
| Proletarians / wage-workers | 存在 | The named subject of history and of the goal. They are spoken for and never speak in their own words. Interests: ending exploitation and precarity, and securing near-term wages and hours. |
| Bourgeoisie | 存在 | Addressed directly as 'you'. Its objections are voiced in the text's paraphrase, then dismissed or redescribed. Interest: preserving property, freedom of trade and existing family and educational forms. |
| Peasants and lower middle class / petty bourgeoisie | 微弱 | Classified as 'conservative' or 'reactionary' and expected to sink. Interest in keeping small property and independence, which the text treats as backward. |
| Women | 微弱 | Discussed mainly within the bourgeois 'community of women' charge. The text states that 'the real point is to do away with the status of women as mere instruments of production', but women do not appear as agents defining their own emancipation. |
| Children | 微弱 | Objects of the policy proposals (free public education, abolition of children's factory labour 'in its present form'). They have no voice. |
| 'Dangerous class' / lumpenproletariat | 微弱 | Labelled 'social scum' and a likely 'bribed tool of reactionary intrigue'. Defined entirely from outside. |
| Colonised and non-European ('barbarian') peoples | 微弱 | Appear only as objects drawn 'into civilisation', with their resistance cast as 'obstinate hatred of foreigners'. Their own interests and definitions are absent. |
| Rival socialists (feudal, clerical, petty-bourgeois, 'True', bourgeois, utopian) | 存在 | Represented through the text's class-standpoint reconstruction and judged by class origin, not by their own arguments. |
| Aristocracy, monarchy, clergy, State police (the 'Powers') | 存在 | Named adversaries who define Communism as a 'spectre'. The Manifesto is written to take that definitional power away from them. |
| Future administrators of the centralised transitional State | 缺席 | They would hold credit, transport and production. The text does not treat them as a group with interests of their own. |
| Nature / future generations | 缺席 | Appear only as 'Subjection of Nature’s forces' and productive potential. They are not treated as constraints or as interest-bearers. |

- **定义权**：The text is a struggle over definitional power. It starts by taking back the definition of Communism from the 'Powers' that call it a 'spectre'. In Section II it takes away the bourgeoisie's authority to define 'freedom', 'individuality', 'culture', 'law' and 'eternal truths', and in Section III the rival socialists' authority to define socialism. It locates the right to define the problem and the goal in the Communists, and justifies this on three grounds: (1) epistemic privilege ('the advantage of clearly understanding the line of march, the conditions, and the ultimate general results'); (2) historical necessity (conclusions 'merely express... actual relations'; the outcome is 'inevitable'); (3) representation of the majority ('the immense majority'; winning 'the battle of democracy'). These three grounds can conflict, most clearly where the majority is peasant and 'conservative', and the text gives no procedure for settling the conflict. It also contains no mechanism by which those it defines can contest the definitions: proletarians, women, peasants and colonised peoples. As an analyst judgment, the legitimacy claimed is therefore mainly epistemic-historical, with the democratic claim subordinate.

##### 观察者效应

- The text is aware of its own performativity. The Manifesto is written to replace the Powers' 'nursery tale' with a self-definition, i.e. to change how Communism is perceived and so what it is.
- Theory is meant to shape its object. Communists 'point out and bring to the front the common interests' and 'instil... the clearest possible recognition of the hostile antagonism'. The class consciousness the text describes as maturing is partly produced by the text and the party (order-two L12).
- Making the property question 'the leading question in each' movement reframes every struggle in the text's own categories. That directs the movements it then cites as evidence.
- The prediction can fulfil itself and can also defeat itself. Announcing an 'inevitable' fall and a call to 'forcible overthrow' can mobilise workers, and it can equally mobilise pre-emptive repression or reform by the 'ruling classes' who are told to 'tremble'. The text does not consider the second effect. (Analyst inference from the closing paragraph.)
- The categories applied to rival socialists ('reactionary', 'utopian', 'bourgeois') are performative labels within the 1847 movement as well as descriptions of it.
- Analyst level: the five-order framework and the falsificationist tests in orders one and three impose a social-science reading that ranks the text by testability. This is itself a framing choice that shapes how the text appears.

##### 框架盲区

- The party as observer: there is no account of its own interests, organisational dynamics, or future control of the centralised State.
- Plural axes of domination: gender, nationality and colonialism are made derivative of class, and harms that would persist after capital is abolished are not modelled.
- A civilisational hierarchy (the 'barbarian', the 'idiocy of rural life', 'the East on the West') is taken for granted and never examined as itself a ruling-class idea.
- Nature is only an object of 'subjection'. There is no limit on the productive-forces objective.
- Scale and generalisability: the universal claims rest on Western European cases, and the 1840s English and French conditions are projected onto Germany and the world.
- Time: there is no horizon, so failure can always be read as 'not yet'.
- Procedure: there is no institutional channel through which the majority, or dissenters within the movement, can revise the goals after the conquest of power.
- Costs and irreversibility: 'despotic inroads' and 'forcible overthrow' are accepted without weighing them against the admitted 'common ruin' branch.

##### 对本分析的自我审计

| 阶次 | 问题 |
|---|---|
| 0 | The round-1 corrections were properly implemented: the author self-location is flagged as inference and the asymmetry as privilege. Classifying the medium as commentary rather than party programme is debatable but is acknowledged in the caveats. No substantive issue remains. |
| 1 | The round-1 corrections were implemented. The analysis judges the text mainly by empirical testability, which is the analyst's chosen standard and not the text's own objective. This is acceptable because it is applied openly, and the order-four extensions record it as a lens bias. Test T5 relies on twentieth-century cases contaminated by the text's own performative influence. The caveat on the antecedent partly covers this, and the order-four extension notes the contamination. No directive is needed. |
| 2 | The round-1 major directive was fully implemented: Party, PropFocus, R19–R21 and L12 are present, the tension is reframed as internal to the text, and the weak-agency scenario is added. The output contains a stray empty key ("": "") at the end. It is a cosmetic artifact with no analytic content. The missing State/apparatus stock is correctly recorded as a gap and an analyst extension, not inserted into the text's model. No substantive issue remains. |
| 3 | The round-1 corrections were implemented: instrumental and final goals are separated, the loss-function question is routed to order four, the 'validating, not exempting' wording is used, and the agency-monitoring extension is added. The presence judgment (implicit, 0.2) holds up: the learning material is locatable and confined to actors and rules. The empty experiments array is honest. No substantive issue remains. |

##### 修订指令

_（无）_

- **已收敛**：是

##### 开放问题

- What criterion, if any, could separate class-conditioned ideas that reveal truth from those that distort, without circularly appealing to the theory being defended?
- When the epistemic vanguard and the actual majority disagree about goals, who should decide, and through what procedure?
- Can 'the free development of each' be operationalised as a success criterion without reintroducing the bourgeois concepts of freedom the text rejects?
- Does a theory meant to change its object stay testable at all? How should later history be read when it was partly shaped by the text?
- Do domination by gender, nation and race, and the domination of nature, dissolve with class, or do they need goals of their own?
- How should the near-term gains of organised workers (wages, hours) be weighed against the long-run objective the text sets: as success, as containment, or as both?

- **text_engagement_note_dummy**：（无）


### 分析者延伸（非原文内容，与上文严格分开）

| 要点 | 判定依据 |
|---|---|
| The asymmetry can be named precisely. The text uses a genetic standard for validity, under which an idea's class origin determines its status, but applies it with opposite signs. A symmetric version would admit that proletarian-standpoint theory can also distort. One example is underestimating the peasantry and the renewing petty bourgeoisie, which the text itself records. Later standpoint epistemology, such as Lukács and feminist standpoint theory, tried to supply the missing criterion, namely that the dominated have a less interested view of the totality. | External intellectual-history knowledge. The asymmetry itself is located in the Section II quotes above. |
| Performativity has a history beyond the text. The Manifesto became a founding document of parties that did take power and did centralise the State. Its descriptions and predictions then shaped the very movements, states and anti-communist reactions that later 'tested' it. Any empirical test of its claims after 1848, including order-one T5, is partly contaminated by the text's own influence. | External historical knowledge. The self-awareness of performativity is grounded in the Preamble and Section IV quotes. |
| There is a tension between two sources of legitimacy: majoritarian-democratic ('immense majority', 'battle of democracy') and epistemic-vanguard ('advantage of clearly understanding the line of march'). It becomes decisive where the two diverge. The text's own example is France, where peasants form a majority it classes as 'conservative'. The text gives no rule for resolving the conflict. | Analyst inference from Section I (peasants, immense majority) and Section II (vanguard advantage, democracy). |
| The analysis itself has a bias. Orders one and three evaluate the text mainly with a Popperian, social-science standard of testability and error-correction. That is one legitimate lens, but it treats a party manifesto as if its main aim were prediction, when it is also a call to action and an act of self-constitution. The audit counts this lens as the analyst's chosen objective, not a neutral one. | Analyst self-audit of orders one and three. |
| The analysis relies heavily on hindsight, through post-1848 real wages, twentieth-century states and the later prefaces. This was consistently labelled as external, which is correct. But it tilts the verdict toward what history 'decided' and away from what was reasonable to infer in 1847–48. | Analyst self-audit of the extensions in orders one through three. |


_本阶共 2 个版本，以上为最终版。_


## 反身迭代历史


### 第 1 轮审计

- 重跑阶次：0、1、2、3

| 目标阶次 | 指令 | 理由 | 严重度 |
|---|---|---|---|
| 2 | Add a state variable 'Party/Theory (Communist clarity and agitation)'. Add these text-explicit links marked 原文明示. Party → Union (+), from 'they point out and bring to the front the common interests of the entire proletariat' and 'instil into the working class the clearest possible recognition of the hostile antagonism' (Section II; Section IV, German paragraph). Party → targeting of PropRel (+), from 'they bring to the front, as the leading question in each, the property question' (Section IV). Defection → Party (+), from bourgeois ideologists 'comprehending theoretically the historical movement as a whole' (end of Section I). Add the reinforcing loop Union → Defection → Party → Union. Move the 'ideas → Union' item out of analyst_extensions; keep only the Gramsci comparison there. In text_model_vs_reconstruction, reword the 'stated vs practised model' tension: the text states both R14 (ideas are downstream) and a party-agency link, so the tension lies inside the text and is not a gap the analyst fills. Note in dynamics that the 'inevitable' outcome in the text's own model depends on this agency loop. | The link is in the text but was recorded as analyst reconstruction, which undercounts what the text contains. It changes the order-2 reading of determinism versus agency and supports the order-1 inevitability critique. | major |
| 0 | In order_profile.o4.rationale, replace 'It also places its own authors socially, as bourgeois ideologists' with 'It describes a portion of bourgeois ideologists going over to the proletariat; reading this as the authors' self-location is an analyst inference.' Replace 'the Communists' own conclusions are exempted' with 'the text applies materialism to its own conclusions but treats that conditionedness as validating (epistemic privilege), never as a source of possible distortion.' | Keeps the text separate from the analyst's inference, and the earlier wording mischaracterises the asymmetry. | minor |
| 1 | Revise the 'misinformed' item on age and sex: either delete it or recast it as 'social status distinctions replaced by price differences (not a contradiction)'. In the A9 assessment and in illogical item 8, change 'self-exemption' to 'asymmetric self-application: own ideas also class-conditioned, but treated as truth-revealing'. Prefix external-knowledge critiques (Smith; later real-wage evidence; 1840s credit theories) with '(external standard)'. Add to test T5 a caveat that whether a case satisfies the antecedent 'class distinctions have disappeared' is itself contested. | Charitable reading, a correct characterisation of the reflexive structure, and clear separation of text and outside knowledge. | minor |
| 3 | In analyst extension 4, state explicitly that 'growth of productive forces' is the text's instrumental goal. Add the text's final criterion ('the free development of each is the condition for the free development of all') as a co-equal success criterion, or flag the choice of metric as a goal question for order 4. In text_self_revision, change 'It rules itself out of revision' to note that its self-placement is validating, not exempting. | The learning design assumed a goal that order 4 questions, and the self-revision description repeats the 'exemption' wording. | minor |


### 第 2 轮审计

- 结束原因：四阶判定已收敛

_（无）_
