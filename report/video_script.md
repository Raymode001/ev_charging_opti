# Video script: "Charging Under Uncertainty" (target 4:50; limit 5:00)

Audience: general (non-specialists). About 650 spoken words at ~140 words/min. **[Slide N]** refers to `slides.pdf`. Speaker split is a suggestion. Times are cumulative.

---

**[Slide 1, title] (0:00–0:15) Speaker 1**
Hi, we're [names]. Our project asks a simple question: when everyone at work plugs in their electric car at once, how do we keep the building's power demand from spiking, without leaving anyone with a dead battery?

**[Slide 2, the problem] (0:15–0:50) Speaker 1**
Companies pay a monthly charge based on their single highest moment of power use, and they must build wiring and transformers for that peak. If every car charges at full speed the moment it arrives, all the morning arrivals stack into one big spike. But a typical car stays parked seven to nine hours and needs only a couple of hours of charging. That slack is the opportunity: spread the charging out, and the peak should drop.

**[Slide 3, data] (0:50–1:25) Speaker 2**
We used real data from Caltech's charging network: almost seventy thousand charging sessions, focusing on a NASA JPL garage with about sixty-five cars a day. The data is messy in very human ways. When drivers say when they'll leave, they're off by more than two hours forty percent of the time. Many cars charge slower than the charger allows. And every other Friday the garage is half empty.

**[Slides 4–6, model, perfect-information result, every weekday] (1:25–2:20) Speaker 2**
We split the day into fifteen-minute slots and wrote an optimization model that decides how fast each car charges in each slot. It minimizes the peak, while guaranteeing every car gets its energy before it leaves. If you knew the whole day in advance, the results are dramatic: the typical daily peak drops from 210 kilowatts to 84, about 58 percent lower. And it's not a lucky average. In this chart, every dot is one weekday: optimized charging sits far to the left every day, equal sharing in the middle, uncontrolled far to the right. That held up across every sensitivity check we ran.

**[Slide 7, the catch] (2:20–2:40) Speaker 3**
But no operator knows the future. Cars show up unannounced, and drivers leave earlier or later than they said. So we built a realistic simulation: every fifteen minutes the controller re-plans using only what it actually knows, and then reality happens.

**[Slide 8, the surprise] (2:40–3:10) Speaker 3**
And here's the surprise. A straightforward optimizer that trusts what drivers say performed *worse* than a simple rule that just splits power equally. It left ten percent of the energy undelivered, compared with three and a half percent for equal sharing at the same peak. Why? Minimizing the peak means postponing charging, and the drivers who leave early go home short. An optimizer is only as good as its information.

**[Slides 9–10, robust and adaptive] (3:10–3:55) Speaker 1**
So we used two ideas from our course. **Robust optimization** asks: what if this driver leaves earlier than usual? Using each driver's own history, it protects against early departures. The more protection, the less energy goes undelivered, at the cost of a somewhat higher peak, which is the classic "price of robustness". **Adaptive optimization** goes further: it looks at how the rest of the day unfolded on the last four same weekdays, and plans now while keeping room for the cars that will probably still arrive. That brought the peak down to within two kilowatts of perfect foresight, and cut undelivered energy by a third. Still, a simple equal split remained surprisingly hard to beat, because the real wildcard is when people leave.

**[Slide 13, planning the cap] (3:55–4:20) Speaker 2**
We also tackled a planning question: what power cap should the site commit to for the month? Planning for an "average day" turned out costly. A two-stage stochastic model that weighs every historical day saved about fifty-five dollars per weekday out of sample.

**[Slide 15, recommendations] (4:20–4:50) Speaker 3**
Our advice to a site operator: don't deploy an optimizer that blindly trusts driver inputs. Protect against early departures, use historical data both to size your power cap and to anticipate arrivals, and always test with realistic data, not perfect foresight. Thanks for watching!

---

### Recording checklist
- Export as **.mp4** (course requirement); keep it under 5:00.
- Put the video link on the **first page of the report** (`author:` field in `report.md`).
