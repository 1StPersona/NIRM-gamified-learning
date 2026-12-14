# -*- coding: utf-8 -*-
# Paper content for IHCAIS 2026 (CEUR one-column template)

TITLE = ("Gamified Virtual Reality Environments in Higher Education: "
         "A Mechanics-by-Immersion Matrix and an AI-Assisted Design Framework")

ABSTRACT = (
    "Virtual reality (VR) and gamification are both promoted as ways to raise student motivation in higher "
    "education, yet course designers have little guidance on which game mechanics suit which kind of VR "
    "environment, and even less on how intelligent, human-centred systems could adapt these choices to "
    "individual learners. This paper reports a theory-driven systematization of the literature published in "
    "2018–2025. Established gamification taxonomies (Deterding et al., Toda et al., Schöbel et al.) and VR "
    "immersion models (Milgram and Kishino, Slater, Radianti et al.) were integrated into a two-dimensional "
    "correspondence matrix that crosses eleven categories of game mechanics with four types of VR environments "
    "ordered by immersion: Desktop-3D/WebVR, Mobile VR/360° video, stationary head-mounted displays (HMD) and "
    "room-scale VR with haptics. Each combination is rated for expected pedagogical effectiveness with respect "
    "to motivational potential, cognitive load and resistance to the novelty effect, and five regularities are "
    "derived from the matrix. The ratings are expert judgements by the author grounded in the reviewed literature; they have not yet been validated empirically and are treated as hypotheses. On this basis we propose a six-step design algorithm and an AI layer in which "
    "session telemetry feeds a learner model and an adaptation policy that selects only matrix-admissible "
    "mechanics, under explicit instructor oversight. The framework is illustrated with a course design case, "
    "“Corporate Network Administration” for IT students, for which a stationary-HMD configuration with ten game "
    "mechanics is substantiated. The results can support instructors, instructional designers and developers "
    "of educational VR platforms and provide testable hypotheses for empirical studies of adaptive, gamified "
    "immersive learning.")

KEYWORDS = ("gamification, virtual reality, higher education, immersive learning, human-centered AI, "
            "adaptive learning, game mechanics, instructional design")

# Body: list of blocks. ('h1', text) ('h2', text) ('p', text) ('table', key) ('figure', key) ('bullets',[...]) ('numbered',[...])
BODY = [
('h1', 'Introduction'),
('p', "In the course of the digital transformation of higher education, virtual reality (VR) is moving from an "
      "experimental tool to a regular component of the educational infrastructure. Market analysts estimated the "
      "global market for VR in education at roughly USD 20–31 billion in 2024–2025, with a projected compound "
      "annual growth of 16–22 % up to 2030–2034 [1, 2]. In universities this growth shows up as fleets of "
      "standalone headsets, cloud VR platforms and specialised products for higher education. In parallel, "
      "gamification has become a common methodological answer to the problem of student motivation and "
      "engagement, especially in distance and blended learning [3, 4]."),
('p', "The two lines of work meet in gamified VR learning environments, and the evidence for this combination is "
      "growing. Systematic reviews report positive effects on cognitive, affective and behavioural engagement "
      "[5, 6, 7], and recent empirical work links the immersive experience in gamified VR teaching to learning "
      "outcomes [8]. At the same time, several problems remain open. The motivational effect of VR is partly a "
      "novelty effect that fades as learners get used to the medium [9]; technology and pedagogy are often designed "
      "separately, and educational practices in immersive environments are rarely made explicit [10, 11]; and, "
      "most importantly for designers, there is no systematic mapping between particular gamification mechanics "
      "and particular types of VR environments. Gamification taxonomies [3, 12, 13] describe game elements without "
      "regard to the medium, whereas VR taxonomies [14, 15, 16] describe the medium without regard to game design."),
('p', "A further gap concerns intelligence and personalisation. The topics of human-centred AI explicitly include "
      "adaptive education technologies and personalised learning [17]. Adaptive gamification [18] and adaptive "
      "VR-based training [19] are active research areas, and AI applications in higher education are expanding "
      "quickly [20]. However, an adaptive system can only choose among options that make sense in the given "
      "environment: a leaderboard that works on a desktop may disturb a learner in room-scale VR, and spatial cues "
      "that work in a headset are unavailable on a phone. Without an explicit model of which mechanics are "
      "admissible in which environment, an adaptation algorithm has no principled action space."),
('p', "The aim of this study is to build a correspondence matrix between game mechanics and VR environment types, "
      "and, on its basis, to develop a design algorithm and an AI-assisted, human-centred framework for gamified VR "
      "courses in higher education. The objectives are: (1) to systematize approaches to classifying game mechanics "
      "in educational gamification; (2) to analyse taxonomies of VR environments and immersion models applicable "
      "to higher education; (3) to define criteria for rating the pedagogical effectiveness of mechanic–environment "
      "combinations; (4) to build and interpret the correspondence matrix; (5) to derive a design algorithm and an "
      "AI layer that uses the matrix as a constraint for adaptation; and (6) to demonstrate the approach on a course "
      "design case."),
('p', "The contribution of the paper is threefold. First, it proposes a two-dimensional “mechanic × VR type” matrix "
      "that integrates gamification taxonomies with immersion models. Second, it turns the matrix into a practical "
      "six-step algorithm for course design. Third, it specifies how the matrix can serve as the admissible action "
      "space of an adaptive, human-centred AI layer, so that personalisation stays pedagogically grounded and "
      "transparent to the instructor. The rest of the paper is organised as follows. Section 2 reviews the "
      "background, Section 3 describes the method, Section 4 presents the matrix, Section 5 introduces the AI layer, "
      "Section 6 presents the design algorithm and the case, Section 7 discusses implications, the validation plan and limitations, and "
      "Section 8 concludes."),

('h1', 'Background and related work'),
('h2', 'Gamification: concepts and taxonomies'),
('p', "Gamification is commonly defined as the use of game design elements in non-game contexts [3]. The definition "
      "separates gamification from game-based learning and from serious games: a serious game is a stand-alone "
      "educational game, whereas gamification adds selected game elements to an existing learning process, which "
      "makes it flexible and scalable [4]. The literature distinguishes three levels of description: game elements "
      "or components (points, badges, levels, progress bars), game mechanics (rules and ways in which the user "
      "interacts with the system) and game dynamics (behavioural patterns that emerge from the interaction, such as "
      "competition, cooperation or the pursuit of achievement) [3, 21]."),
('p', "Among formal classifications, the taxonomy of Toda et al. is the most operational one for education because it "
      "was validated in educational settings [12]. It groups 21 game elements into five dimensions: performance or "
      "measurement, ecological, social, personal and fictional. Schöbel et al. proposed a holistic taxonomy of "
      "gamification elements derived from a systematic review and validated through expert interviews, which "
      "describes elements by their design characteristics rather than by name [13]. Critical studies emphasise that "
      "extrinsic stimuli such as points and rankings mainly produce short-term effects, while sustained changes in "
      "learning behaviour require intrinsic motivation built on the experience of progress, autonomy and "
      "competence [22]. This observation is central for VR, where the first enthusiasm is strong but fades [9]."),
('h2', 'Virtual reality: immersion, presence and a four-level typology'),
('p', "VR is understood here as a combination of hardware and software that produces a three-dimensional interactive "
      "environment which the user perceives as surrounding space. Slater stresses that a strict definition of VR "
      "requires not only a computer-generated world but also a system that delivers perception which changes with "
      "the position of the head (head tracking) [14]. Most classifications of VR environments rest on the "
      "reality–virtuality continuum of Milgram and Kishino [15] and on a three-level division into non-immersive, "
      "semi-immersive and immersive systems."),
('p', "Two related concepts have to be kept apart. Immersion is an objective property of the system, the degree of "
      "sensory fidelity it provides, whereas presence is the subjective psychological experience of “being there” "
      "[14]. The distinction matters for education: the technical parameters of the system set the potential depth of "
      "the experience, but the learning effect depends on how far this potential turns into presence and "
      "engagement. In their systematic review of immersive VR in higher education, Radianti et al. identified 18 "
      "application domains and found that most studies did not build on an explicitly stated learning theory [16]."),
('p', "With the arrival of consumer standalone headsets (Meta Quest 2/3, Pico 4, Apple Vision Pro) the three-level "
      "classification needs refinement. We therefore use a four-level typology that considers both sensory fidelity "
      "and the physical mobility of the user: (1) Desktop-3D/WebVR, three-dimensional environments on a monitor "
      "without an HMD; (2) Mobile VR/360° video, semi-immersive environments on smartphones and smartphone-based "
      "viewers; (3) HMD-stationary, immersive environments on standalone or PC-tethered headsets with limited freedom "
      "of movement, typically seated or standing in place; (4) room-scale VR with haptics, fully immersive environments "
      "with six degrees of freedom, physical walking and tactile feedback devices. Table 1 summarises the "
      "characteristics of the four types."),
('table', 'types'),
('p', "Technical quality is part of the picture as well. A large part of immersive educational content, especially at "
      "level 2, is 360° video. Classical quality metrics such as PSNR, SSIM and VMAF were designed for planar video "
      "and transfer poorly to spherical formats; a composite metric for 360° video in VR applications (VR-QM), "
      "validated against subjective scores, has recently been proposed for this purpose [23]. Empirical work also "
      "formalises technical thresholds for learning in gamified VR, for example a frame rate of at least 90 FPS and "
      "latency below 60 ms for knowledge of high cognitive complexity [8]."),
('h2', 'Gamified VR in higher education'),
('p', "Research on the integration of gamification and VR has been growing since 2018–2020. A systematic review by "
      "Mystakidis et al. shows that social VR environments in higher education support deep and meaningful learning "
      "and cognitive, affective and behavioural engagement [6]. Pirker and Dengel reviewed the use of 360° video and "
      "fully interactive VR in education and showed that both formats have distinct strengths and that interactive "
      "three-dimensional environments foster intrinsic motivation [7]. A systematic review by Lampropoulos and "
      "Kinshuk concludes that gamified VR environments are associated with higher motivation, engagement and "
      "academic performance than traditional formats [5]. A review of reviews by Zhong et al. lists the constraints "
      "of educational VR, including cost, cybersickness, content production and teacher readiness, and formulates a "
      "research agenda [10]. None of these studies, however, offers a systematic link between specific mechanics "
      "and specific environment types."),
('h2', 'AI for adaptive gamification and adaptive VR'),
('p', "Human-centred AI aims at systems that are reliable, safe and trustworthy and that augment rather than replace "
      "human control [17]. In education, AI applications are dominated by profiling and prediction, intelligent "
      "tutoring, assessment and adaptive systems, while the pedagogical perspective and the role of educators are "
      "often underrepresented [20]. Adaptive gamification tailors game elements to the learner, for example to the "
      "player type, the current motivation or performance; the review by Hallifax et al. shows that most adaptive "
      "systems adapt the choice of elements statically on the basis of a questionnaire, and that dynamic, data-driven "
      "adaptation is still rare [18]. In VR, Zahabi and Abdul Razak reviewed adaptive VR-based training and proposed a "
      "framework in which performance and physiological measures drive the adaptation of task difficulty and "
      "feedback [19]. These lines of work rarely consider the type of VR environment as a constraint, which is the "
      "gap that the framework in Section 5 addresses."),

('h1', 'Materials and methods'),
('h2', 'Research design and literature selection'),
('p', "The study is a theory-driven systematization of the literature that leads to a two-dimensional taxonomic matrix. "
      "Its methodological basis is an adapted PRISMA procedure for systematic reviews, followed by matrix "
      "construction and expert rating. Sources were searched in Scopus, Web of Science, IEEE Xplore, the ACM "
      "Digital Library, SpringerLink and eLibrary for the period 2018–2025. The queries combined English and Russian "
      "keywords: “gamification”, “virtual reality”, “immersive learning”, “higher education”, “taxonomy”, “game "
      "elements”, “adaptive”, and their Russian equivalents. Inclusion criteria were: peer-reviewed publications "
      "(journal articles, conference papers, systematic reviews and meta-analyses); direct relevance to the "
      "intersection of gamification, VR and higher education, or to the adaptation of gamified or immersive "
      "learning; and an explicit description of the method. Technical papers without an educational focus, papers "
      "limited to school education and duplicates were excluded. Earlier seminal works that define the concepts "
      "(for example [3, 15, 22]) were added by backward snowballing."),
('h2', 'Axis 1: game mechanics'),
('p', "The mechanics axis is based on the extended taxonomy of Toda et al. [12] and the holistic taxonomy of Schöbel "
      "et al. [13]. Elements that are closely related in function were merged, and the categories were adapted to "
      "the VR context, which resulted in eleven categories: M1 points and scores; M2 badges and achievements; "
      "M3 levels and progression; M4 progress visualisation; M5 rewards and virtual items; M6 leaderboards and "
      "competition; M7 cooperation and social interaction; M8 narrative and storytelling; M9 avatars and "
      "customisation; M10 real-time feedback and hints; M11 exploration tasks and quests."),
('h2', 'Axis 2: VR environment types'),
('p', "The environment axis uses the four-level typology described in Section 2.2 and Table 1. For each type the "
      "following parameters were taken into account: the number of degrees of freedom (DoF), spatial tracking, "
      "hand controllers or hand tracking, haptic feedback and the approximate cost of a workstation."),
('h2', 'Rating scheme'),
('p', "Each mechanic–environment combination was rated on a three-point scale: “+” (high effectiveness: the mechanic "
      "can be implemented fully and its educational effect is supported by the literature); “±” (partial "
      "effectiveness: implementation is possible but requires adaptation or is limited by the technical parameters "
      "of the environment); “−” (low effectiveness: implementation is technically possible but gives no meaningful "
      "motivational or cognitive effect). The rating considered three factors: (a) motivational potential of the "
      "mechanic in the given environment; (b) the risk of increasing extraneous cognitive load, for example through "
      "interface elements that compete with the task for attention; and (c) robustness to the novelty effect, that "
      "is, whether the mechanic can sustain engagement after the first sessions. The ratings were assigned by the "
      "author on the basis of the reviewed evidence and are treated as hypotheses for empirical validation; the "
      "procedure planned for their validation is described in Section 7.2."),

('h1', 'Results: the mechanics-by-immersion matrix'),
('p', "The proposed matrix is a two-dimensional table whose rows are the eleven categories of game mechanics and whose "
      "columns are the four types of VR environments ordered by increasing immersion. Each cell contains the "
      "integral rating of the pedagogical effectiveness of the combination according to the scheme above. The full "
      "matrix is shown in Table 2."),
('table', 'matrix'),
('p', "The analysis of the matrix reveals five regularities."),
('p', "Regularity 1: basic progress mechanics are universal. Points, badges and levels (M1–M3) are rated as highly "
      "effective in all four environment types, because they act mainly as abstract motivational signals and do not "
      "depend on interface solutions tied to a particular level of immersion. They form a common core that can be "
      "transferred between environments and between versions of a course."),
('p', "Regularity 2: social mechanics gain effectiveness with immersion. The effectiveness of cooperation (M7) and avatar "
      "customisation (M9) increases with the degree of immersion. In Desktop-3D and Mobile VR these mechanics can be "
      "implemented only in a limited way, whereas in HMD-stationary and room-scale environments they create social "
      "presence and the feeling of joint activity, which is consistent with the findings on social VR [6]."),
('p', "Regularity 3: competition loses effectiveness in room-scale environments. Leaderboards (M6) work well in "
      "Desktop-3D, Mobile VR and HMD-stationary environments, but their effectiveness drops in room-scale environments "
      "with haptics. There, the affective component of the experience is strong and external competition can "
      "conflict with the state of flow, reducing intrinsic motivation; physical activity also raises safety "
      "concerns when learners hurry to climb a ranking."),
('p', "Regularity 4: narrative gains effectiveness with sensory engagement. Narrative mechanics (M8) become more "
      "effective from Desktop-3D to room-scale environments, because stronger sensory involvement deepens the "
      "experience of the plot and creates an emotional link with the learning content. Mobile VR with 360° video is "
      "already well suited to narrative, which explains its “+” rating in this row."),
('p', "Regularity 5: real-time feedback is critical everywhere but must change form. Real-time feedback and hints (M10) "
      "are important at all levels of immersion, but their implementation differs. In desktop environments classical "
      "interface solutions such as pop-up messages are sufficient, whereas immersive environments require "
      "feedback embedded in the space (highlighted objects, sound markers, diegetic indicators) that does not break "
      "presence. In Mobile VR the limited input makes rich feedback harder, hence the “±” rating."),
('p', "It is also notable that the HMD-stationary column contains only “+” ratings. This environment combines sufficient "
      "sensory fidelity, hand interaction and social presence with moderate cost and no need for a dedicated room, "
      "which makes it the most versatile choice for gamified university courses at present. Mobile VR has the most "
      "“±” ratings because of its limited interaction and three degrees of freedom."),
('p', "Finally, the current matrix contains no “−” ratings: every one of the 44 cells is rated either “+” (33 cells) or "
      "“±” (11 cells). This reflects the selection of the eleven mechanic categories, which were taken from taxonomies "
      "validated in educational settings and are therefore all implementable to some degree in every environment, and "
      "the fact that the reviewed literature reports limitations of particular combinations rather than an absence of "
      "effect. The absence of “−” ratings is itself a hypothesis to be tested: it may indicate that the three-point "
      "scale is too coarse at its lower end, and the validation study in Section 7.2 explicitly asks experts whether "
      "any combination should be rated “−”."),

('h1', 'A human-centred AI layer for adaptive gamified VR'),
('p', "The matrix is a design-time tool, but it can also act at run time as the admissible action space of an adaptive "
      "system. Figure 1 shows the proposed framework. At design time the instructor fixes the learning outcomes and "
      "the constraints and uses the matrix to select a VR type and a core set of mechanics. At run time an AI layer "
      "personalises the experience within this set."),
('figure', 'fig1'),
('p', "The AI layer consists of four components that form a closed loop."),
('bullets', [
    "Telemetry. The VR application logs learner actions, errors, completion time, use of hints and, where available, "
    "head and hand pose and comfort signals such as session length and breaks. In headset-based environments these "
    "data are produced as a by-product of interaction and require no additional sensors.",
    "Learner model. Telemetry is aggregated into an estimate of the knowledge state for each skill, a profile of "
    "preferences for game elements (for example, an inclination towards competition or cooperation) and indicators "
    "of engagement and fatigue. Rating-based or Bayesian knowledge-tracing models are suitable for the knowledge "
    "state, and questionnaire-based player-type profiles can be used as a prior that is updated by observed "
    "behaviour, which addresses the static nature of most adaptive gamification systems [18].",
    "Adaptation policy. The policy adjusts task difficulty, the timing and form of hints and the choice of game "
    "mechanics. Its action space is restricted to the mechanics rated “+” in the column of the selected environment, "
    "and to “±” mechanics only if the designer has provided an adapted implementation (step 5 of the algorithm in "
    "Section 6). For example, the policy may reduce the visibility of the leaderboard for a learner whose "
    "performance drops after ranking updates, and emphasise cooperative tasks or narrative progress instead.",
    "Delivery. Adapted content is delivered in the form appropriate to the environment, such as spatial cues in an "
    "HMD, a virtual tutor or conversational agent embedded in the scene, or rewards in the virtual inventory.",
]),
('p', "Following the principles of human-centred AI [17], the framework keeps the instructor in control. Every adaptation "
      "is recorded in an adaptation log with a short, human-readable reason, the instructor sees the learner model and "
      "can override the policy through a dashboard, and learners can opt out of competitive mechanics. Analytics are "
      "computed in the institutional LMS, and only aggregated data leave the VR device, which reduces privacy risks "
      "associated with pose and behavioural data. These features also answer the concern that AI in higher "
      "education is often developed without considering the role of educators [20]."),
('p', "The matrix gives the adaptation policy two benefits. First, it reduces the search space and prevents adaptations "
      "that are technically possible but pedagogically harmful in the given environment. Second, it makes adaptation "
      "explainable, because each decision can be traced back to a rated cell of the matrix and to the learner model. "
      "The same structure can be used for offline evaluation: an adaptive policy can be compared with a static "
      "assignment of mechanics in a simulation or in a controlled study before it is deployed to students."),

('h1', 'Design algorithm and course case'),
('h2', 'Six-step design algorithm'),
('p', "Based on the matrix and its interpretation, we developed a six-step algorithm for designing a gamified VR course "
      "in higher education (Table 3). The algorithm is a sequence of decisions that allows an instructor or "
      "instructional designer to choose the configuration of the VR environment and the set of game mechanics on "
      "the basis of the subject, the target group and the available resources."),
('table', 'algorithm'),
('p', "The algorithm can be applied in two directions. It can start from the pedagogical goals, when the type of target "
      "knowledge is fixed first and determines the environment, or from the resources, when technological "
      "constraints are fixed first and limit the set of feasible mechanics. This makes it suitable both for new "
      "courses designed from scratch and for the modernisation of existing programmes under limited resources. The "
      "algorithm is consistent with current approaches to the instructional design of immersive environments, in "
      "particular with the need to make educational practices in immersive environments explicit [11]. Step 6 "
      "connects the algorithm with the AI layer of Section 5: the feedback loop designed at this step is the loop in "
      "which run-time adaptation operates."),
('h2', 'Case: a gamified VR course on corporate network administration'),
('p', "To demonstrate the algorithm, we consider the design of a gamified VR course in IT education. The subject area "
      "was chosen because of the high demand for network specialists in the higher education system of Kazakhstan, "
      "the large share of procedural learning tasks, and the clear limitations of traditional laboratory work in "
      "network administration: the risk of disrupting real equipment, the limited number of network devices in "
      "university laboratories, and the difficulty of simulating failures and incidents."),
('p', "Step 1. The course “Corporate Network Administration” develops mainly procedural skills: configuring routers and "
      "switches, setting up VLANs, diagnosing network faults and deploying VPN connections. A significant part is "
      "metacognitive, namely decision-making strategies in incident situations. Declarative knowledge (the OSI and "
      "TCP/IP models, routing protocols) plays a subordinate role and can remain in traditional formats."),
('p', "Step 2. The constraints include a budget at the level of a consumer standalone headset per workstation; the "
      "absence of dedicated room-scale spaces in most universities; simultaneous work of a group of 15–20 students; "
      "compatibility with the existing LMS; and the need for collaborative tasks that model the teamwork of an IT "
      "department."),
('p', "Step 3. Given the dominance of procedural knowledge, the budget and the need to work in an ordinary classroom, "
      "the optimal choice is an HMD-stationary environment on consumer standalone headsets (Meta Quest 3, Pico 4). "
      "It offers sufficient sensory fidelity for manipulating virtual network equipment, supports 6DoF in seated mode, "
      "does not need a dedicated tracked space and allows group work given stable Wi-Fi coverage."),
('p', "Steps 4 and 5. In the HMD-stationary column of the matrix (Table 2) all eleven mechanic categories are rated as "
      "highly effective. Taking the pedagogical goals into account, ten mechanics were included in the core set; their "
      "implementation is shown in Table 4."),
('table', 'case'),
('p', "The category “exploration tasks and quests” (M11) was not included in its classical form. For a procedural course "
      "it is more productive to use incident-response scenarios, which formally belong to quests but are implemented "
      "through the narrative mechanic (M8). This shows that categories can be merged within a concrete design."),
('p', "Step 6. For the HMD-stationary environment a three-level feedback loop was designed: (1) immediate spatial "
      "indication of the correctness of actions (highlighted elements, sound markers); (2) an intermediate summary at "
      "the end of a scenario (time, number of errors, hints used); (3) final analytics at the end of a module, computed "
      "in the LMS. The AI layer operates on this loop: telemetry from levels 1 and 2 updates the learner model, which "
      "sets the difficulty of the next incident scenario, the timing of hints and the visibility of the group "
      "leaderboard, while the instructor reviews the adaptation log at level 3. Where 360° video is used for "
      "introductory scenes, the perceived quality of the delivered content under adaptive streaming can be monitored "
      "with the VR-QM metric [23], so that the bitrate can be adjusted to the conditions of a particular workstation."),
('p', "The expected effects of the course include a substantial increase in practical training, because one set of "
      "headsets gives access to a virtual network of arbitrary size, comparable to 20–30 units of real equipment; "
      "higher motivation and engagement; and an objective assessment of procedural skills based on automatically "
      "recorded actions. The implementation also requires solving practical tasks: developing or acquiring "
      "specialised VR software, preparing teaching staff, and respecting health requirements for continuous headset "
      "use, with sessions of no more than 30–40 minutes and mandatory breaks."),

('h1', 'Discussion'),
('h2', 'Implications'),
('p', "The matrix and the algorithm address a practical question that instructors face when they plan a VR course: which "
      "game mechanics to use in the environment they can afford. The five regularities show that the answer is not "
      "uniform. Basic progress mechanics transfer across environments, social and narrative mechanics benefit from "
      "immersion, and competition and feedback require more care as immersion grows. These observations agree with "
      "reviews that report positive but heterogeneous effects of gamified VR [5, 10] and with the view that the "
      "pedagogical design, not the technology alone, determines the outcome [10, 11, 16]."),
('p', "The AI layer extends this design-time guidance to run time. Its main idea, using a pedagogically rated matrix as "
      "the action space of an adaptive policy, is simple, but it connects two lines of research that have so far "
      "developed separately: adaptive gamification [18] and adaptive VR training [19]. It also follows the "
      "requirements of human-centred AI [17]: the instructor remains responsible for the configuration, adaptations "
      "are logged and explained, and learners keep control over competitive elements."),
('h2', 'Validation plan and falsifiability'),
('p', "The ratings in Table 2 will be validated in two stages. In the first stage, a Delphi study with independent "
      "experts (university instructors who teach with VR, instructional designers and developers of educational VR "
      "applications) will rate all 44 cells on the same scale in two to three anonymous rounds with controlled "
      "feedback. Inter-rater agreement will be measured with Fleiss’ kappa for each round, and a cell will be considered "
      "confirmed when the experts’ modal rating coincides with the author’s rating and agreement on that cell reaches "
      "a predefined consensus threshold. Experts will also be asked whether any combination deserves a “−” rating and "
      "whether a finer scale is needed."),
('p', "In the second stage, the matrix and the AI layer will be tested in a controlled experiment in the course "
      "“Corporate Network Administration”. The baseline is a static assignment of mechanics: all learners receive the "
      "same core set of mechanics selected by the matrix (Table 4). It is compared with the adaptive policy of Section 5, "
      "which selects mechanics for each learner within the same admissible set; learning outcomes, motivation and "
      "engagement will be reported as effect sizes with confidence intervals. The matrix would be falsified if, in such "
      "experiments, mechanics rated “+” for an environment show no motivational or learning effect there, or if mechanics "
      "rated “±” perform as well as or better than mechanics rated “+” in the same environment. The AI layer would be "
      "falsified if the adaptive policy does not outperform the static baseline."),
('h2', 'Limitations'),
('p', "The study has several limitations. First, the matrix is based on a systematization of the literature and on "
      "ratings assigned by the author; it has not yet been validated empirically or by an independent expert panel. "
      "Second, the three-point scale is coarse and does not capture differences between subject areas or learner "
      "groups. Third, the AI layer is specified at the level of architecture and has not been implemented or evaluated "
      "with students. Fourth, the case study demonstrates the applicability of the algorithm but does not measure "
      "learning outcomes. These limitations define the next steps described in Section 7.2: an expert Delphi study to calibrate the ratings, "
      "a prototype of the AI layer for the network administration course, and a controlled experiment comparing a "
      "static and an adaptive assignment of mechanics."),

('h1', 'Conclusion'),
('p', "This paper systematized research on the integration of gamification into VR environments in higher education and "
      "linked it to human-centred AI. Based on an adapted PRISMA procedure, the existing taxonomies of game mechanics "
      "(Deterding, Toda, Schöbel) and models of immersion (Milgram and Kishino, Slater, Radianti) were analysed, and it "
      "was shown that the literature lacks an integrating model of the correspondence between specific mechanics and "
      "types of VR environments."),
('p', "The main contribution is a two-dimensional matrix that maps eleven categories of game mechanics to four types of "
      "VR environments ordered by immersion, together with five regularities derived from it. On the basis of the "
      "matrix, a six-step design algorithm and an AI layer were proposed, in which a learner model and an adaptation "
      "policy personalise the gamified experience within the set of mechanics admissible in the chosen environment, "
      "under instructor oversight. The applicability of the approach was demonstrated on the design of the course "
      "“Corporate Network Administration”, for which an HMD-stationary environment and a set of ten mechanics were "
      "substantiated."),
('p', "The results can be used by instructors, instructional designers and developers of educational VR platforms in "
      "Kazakhstan and elsewhere. Future work includes empirical validation of the matrix, implementation and "
      "evaluation of the adaptive AI layer, transfer of the algorithm to other disciplines, and an economic model for "
      "the adoption of gamified VR solutions."),
]

GENAI = ("During the preparation of this work, the author used Claude (Anthropic) for translation from Russian into "
         "English, language editing, checking bibliographic data against Crossref, drawing Figure 1 from the author’s "
         "description and formatting the manuscript in the CEUR template. The research question, the literature "
         "selection, the systematization of mechanics and VR types, all ratings in the matrix, the design algorithm, the "
         "AI-layer architecture and the course case are the author’s own work. After using this tool, the author "
         "reviewed and edited the content as needed and takes full responsibility for the publication’s content.")

DATA = ("The matrix ratings with their justifications (CSV), the list of cited sources with DOIs or URLs, Figure 1 and "
        "the scripts that build this manuscript are openly available at https://github.com/1StPersona/nirm-gamified-learning "
        "(folder docs/vr-article, commit {COMMIT}).")

TABLES = {
'types': {
  'num': 'Table 1', 'caption': 'Four-level typology of VR environments used in the study',
  'widths': [2.6, 2.6, 2.6, 2.6, 2.6],
  'rows': [
    ['Parameter', 'Desktop-3D / WebVR', 'Mobile VR / 360°', 'HMD-stationary', 'Room-scale + haptics'],
    ['Display', 'Monitor', 'Smartphone, simple viewer', 'Standalone or PC headset', 'Headset with tracked space'],
    ['Degrees of freedom', 'None (mouse, keyboard)', '3DoF (head rotation)', '6DoF, seated or standing', '6DoF with walking'],
    ['Input', 'Mouse, keyboard', 'Gaze, single button', 'Controllers, hand tracking', 'Controllers, haptic devices'],
    ['Immersion', 'Low', 'Medium', 'High', 'Very high'],
    ['Cost per workstation', 'Lowest', 'Low (own phones)', 'Moderate', 'High (equipment and room)'],
  ]},
'matrix': {
  'num': 'Table 2', 'caption': 'Correspondence matrix of game mechanics and VR environment types',
  'widths': [5.2, 2.4, 2.4, 2.4, 2.4], 'center_from': 1,
  'rows': [
    ['Game mechanic', 'Desktop-3D / WebVR', 'Mobile VR / 360°', 'HMD-stationary', 'Room-scale + haptics'],
    ['M1 Points and scores', '+', '+', '+', '+'],
    ['M2 Badges and achievements', '+', '+', '+', '+'],
    ['M3 Levels and progression', '+', '+', '+', '+'],
    ['M4 Progress visualisation', '+', '±', '+', '+'],
    ['M5 Rewards and virtual items', '+', '±', '+', '+'],
    ['M6 Leaderboards and competition', '+', '+', '+', '±'],
    ['M7 Cooperation and social interaction', '±', '±', '+', '+'],
    ['M8 Narrative and storytelling', '±', '+', '+', '+'],
    ['M9 Avatars and customisation', '±', '±', '+', '+'],
    ['M10 Real-time feedback and hints', '+', '±', '+', '+'],
    ['M11 Exploration tasks and quests', '±', '±', '+', '+'],
  ],
  'note': 'Note: “+” high pedagogical effectiveness; “±” partial effectiveness, adaptation required; “−” low effectiveness.'},
'algorithm': {
  'num': 'Table 3', 'caption': 'Six-step algorithm for designing a gamified VR course',
  'widths': [1.0, 9.6, 3.4],
  'rows': [
    ['Step', 'Content', 'Output'],
    ['1', 'Determine the type of target knowledge: declarative (facts, concepts, classifications), procedural (sequences '
          'of operations, algorithms of action) or metacognitive (decision-making strategies, reflection).',
          'Profile of course learning outcomes'],
    ['2', 'Analyse constraints: budget per workstation, availability of rooms and headsets, group size, mobility and '
          'safety requirements, LMS integration.', 'List of constraints'],
    ['3', 'Choose the VR environment type (matrix column) using steps 1–2: Desktop-3D for the lowest budget and mainly '
          'declarative knowledge; Mobile VR for mass reach using students’ own phones; HMD-stationary for procedural '
          'tasks that need sensory fidelity; room-scale with haptics for fine motor and spatial skills.',
          'VR environment type'],
    ['4', 'Form the core set of mechanics from the rows rated “+” in the selected column, keeping those relevant to the '
          'course goals.', 'Core mechanic set'],
    ['5', 'Adapt the “±” mechanics that are pedagogically important by designing technical solutions that compensate '
          'for the limitations of the environment.', 'Extended mechanic set'],
    ['6', 'Design the feedback loop and assessment for the chosen environment (pop-up hints on desktop, spatial cues in '
          'an HMD, haptic signals in room-scale) and define the telemetry and adaptation rules for the AI layer.',
          'Gamified VR course with adaptive feedback loop'],
  ]},
'case': {
  'num': 'Table 4', 'caption': 'Implementation of game mechanics in the VR course “Corporate Network Administration”',
  'widths': [0.8, 4.0, 9.2],
  'rows': [
    ['No.', 'Game mechanic', 'Implementation in the course'],
    ['1', 'Points and scores', 'Points for correct device configuration, completion time and error-free diagnostics'],
    ['2', 'Badges and achievements', 'Badges “Junior Network Admin”, “VLAN Master”, “Troubleshooter” for completing course modules'],
    ['3', 'Levels and progression', 'Six difficulty levels, from configuring a single device to deploying a corporate network of 20+ nodes'],
    ['4', 'Progress visualisation', 'A 3D map of the corporate network on which new segments open as topics are completed'],
    ['5', 'Rewards and virtual items', 'Access to advanced virtual tools (traffic analysers, cable testers) after completing stages'],
    ['6', 'Leaderboards and competition', 'Weekly rankings by scenario speed and number of resolved incidents, computed within groups to avoid negative effects; visibility can be reduced by the adaptation policy'],
    ['7', 'Cooperation and social interaction', 'Joint network deployment in teams of 2–3 students with roles (network engineer, security engineer, operator)'],
    ['8', 'Narrative and storytelling', 'Storyline “Internship in the IT department of a large company”: the student moves from intern to senior engineer; incident-response scenarios'],
    ['9', 'Avatars and customisation', 'Personalisation of the avatar (uniform, badge, virtual desk) as the course progresses'],
    ['10', 'Real-time feedback and hints', 'Spatial hints (highlighting the correct port, pop-up diagnostic data) that do not break immersion; timing set by the learner model'],
  ]},
}

FIGURES = {
 'fig1': {'file': 'fig1.png', 'width_cm': 14.0,
          'caption': 'Figure 1: AI-assisted, human-centred framework for gamified VR courses. The matrix defines the set '
                     'of admissible mechanics at design time; at run time telemetry updates a learner model, and an '
                     'adaptation policy personalises difficulty, hints and mechanics within this set under instructor oversight.'},
}

REFERENCES = [
 "Fortune Business Insights, Virtual reality in education market size, share & growth analysis report, 2034, 2025. URL: https://www.fortunebusinessinsights.com/industry-reports/virtual-reality-in-education-market-101696.",
 "Mordor Intelligence, Virtual reality (VR) market in education: Industry analysis 2025–2030, 2025. URL: https://www.mordorintelligence.com/industry-reports/virtual-reality-vr-market-in-education.",
 "S. Deterding, D. Dixon, R. Khaled, L. Nacke, From game design elements to gamefulness: Defining “gamification”, in: Proceedings of the 15th International Academic MindTrek Conference, ACM, 2011, pp. 9–15. doi:10.1145/2181037.2181040.",
 "Z. Zainuddin, S. K. W. Chu, M. Shujahat, C. J. Perera, The impact of gamification on learning and instruction: A systematic review of empirical evidence, Educational Research Review 30 (2020) 100326. doi:10.1016/j.edurev.2020.100326.",
 "G. Lampropoulos, Kinshuk, Virtual reality and gamification in education: A systematic review, Educational Technology Research and Development 72 (2024) 1691–1785. doi:10.1007/s11423-024-10351-3.",
 "S. Mystakidis, E. Berki, J.-P. Valtanen, Deep and meaningful e-learning with social virtual reality environments in higher education: A systematic literature review, Applied Sciences 11 (2021) 2412. doi:10.3390/app11052412.",
 "J. Pirker, A. Dengel, The potential of 360° virtual reality videos and real VR for education: A literature review, IEEE Computer Graphics and Applications 41 (2021) 76–89. doi:10.1109/MCG.2021.3067999.",
 "J. Lin, Immersive experience in virtual reality gamification teaching: Analysis of the mediating effect on educational learning outcomes, Scientific Reports 16 (2026) 2267. doi:10.1038/s41598-025-32176-7.",
 "J. Jiang, L. K. Fryer, The effect of virtual reality learning on students’ motivation: A scoping review, Journal of Computer Assisted Learning 40 (2024) 360–373. doi:10.1111/jcal.12885.",
 "Y. Zhong, C. Li, J. Jiang, L. K. Fryer, A. Shum, A review of reviews on virtual reality in educational context: Constraints, implications, and research agendas, Journal of Educational Computing Research 64 (2026) 439–492. doi:10.1177/07356331251396405.",
 "D. Beck, L. Morgado, P. O’Shea, Educational practices and strategies with immersive learning environments: Mapping of reviews for using the metaverse, IEEE Transactions on Learning Technologies 17 (2024) 319–341. doi:10.1109/TLT.2023.3243946.",
 "A. M. Toda, A. C. T. Klock, W. Oliveira, P. T. Palomino, L. Rodrigues, L. Shi, I. Bittencourt, I. Gasparini, S. Isotani, A. I. Cristea, Analysing gamification elements in educational environments using an existing gamification taxonomy, Smart Learning Environments 6 (2019) 16. doi:10.1186/s40561-019-0106-1.",
 "S. M. Schöbel, A. Janson, M. Söllner, Capturing the complexity of gamification elements: A holistic approach for analysing existing and deriving novel gamification designs, European Journal of Information Systems 29 (2020) 641–668. doi:10.1080/0960085X.2020.1796531.",
 "M. Slater, Immersion and the illusion of presence in virtual reality, British Journal of Psychology 109 (2018) 431–433. doi:10.1111/bjop.12305.",
 "P. Milgram, F. Kishino, A taxonomy of mixed reality visual displays, IEICE Transactions on Information and Systems E77-D (1994) 1321–1329. URL: https://global.ieice.org/en_transactions/information/10.1587/e77-d_12_1321/_p.",
 "J. Radianti, T. A. Majchrzak, J. Fromm, I. Wohlgenannt, A systematic review of immersive virtual reality applications for higher education: Design elements, lessons learned, and research agenda, Computers & Education 147 (2020) 103778. doi:10.1016/j.compedu.2019.103778.",
 "B. Shneiderman, Human-centered artificial intelligence: Reliable, safe & trustworthy, International Journal of Human–Computer Interaction 36 (2020) 495–504. doi:10.1080/10447318.2020.1741118.",
 "S. Hallifax, A. Serna, J.-C. Marty, É. Lavoué, Adaptive gamification in education: A literature review of current trends and developments, in: Transforming Learning with Meaningful Technologies (EC-TEL 2019), volume 11722 of Lecture Notes in Computer Science, Springer, Cham, 2019, pp. 294–307. doi:10.1007/978-3-030-29736-7_22.",
 "M. Zahabi, A. M. Abdul Razak, Adaptive virtual reality-based training: A systematic literature review and framework, Virtual Reality 24 (2020) 725–752. doi:10.1007/s10055-020-00434-w.",
 "O. Zawacki-Richter, V. I. Marín, M. Bond, F. Gouverneur, Systematic review of research on artificial intelligence applications in higher education – where are the educators?, International Journal of Educational Technology in Higher Education 16 (2019) 39. doi:10.1186/s41239-019-0171-0.",
 "K. Werbach, D. Hunter, For the Win: How Game Thinking Can Revolutionize Your Business, Wharton Digital Press, Philadelphia, 2012. ISBN 978-1-61363-023-5.",
 "J. Hamari, J. Koivisto, Why do people use gamification services?, International Journal of Information Management 35 (2015) 419–431. doi:10.1016/j.ijinfomgt.2015.04.006.",
 "K. V. Litvinova, Y. K. Mailybayev, Optimization and validation of a weighted quality metric for 360° video in VR applications, unpublished manuscript (preprint, available from the authors on request), Satbayev University, Almaty, 2026.",
 # [10] is Zhong et al.: keep numbering consistent below via mapping
]
