Day 11/100 · AI × Architecture

A sun study of a Barcelona block takes 2.5 seconds. I trained a tiny neural network that answers in 0.2 µs ☀️

→ 800 random massings of an Eixample block (4 wing heights, 6–30 m) run through my Day 09 sun engine (Ladybug method, 21 March)
→ a 4 → 64 → 64 → 2 network learns courtyard sun from the four heights
→ on 160 massings it never saw: R² 0.995, off by ≈3 minutes of sun
→ 10,000 design options: 7 hours of simulation vs 2 ms

Honest bit: a straight line scores R² 0.991 on the same test. Try the boring model first. The network only earns its place when the problem gets harder (full sun maps, more inputs), and that's coming later in the 100 days.

Also learned: the slow part wasn't the AI, it was the simulation. Rewriting the ray test as matrix products made it 9× faster with identical results.

Code + data: link in bio (github.com/snehashenoy-ux/100-days-ai-arch)

#100DaysOfCode #buildinpublic #computationaldesign #architecture #machinelearning #daylight #ladybugtools #barcelona #eixample #aiarchitecture
