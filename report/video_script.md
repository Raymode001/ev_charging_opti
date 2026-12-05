# Video script: "Charging Under Uncertainty" — executive pitch (limit 5:00)

Follows the professor's guidance: an executive pitch with problem → data → method (briefly, no specifications) → what we tried → results and insights → why the solution makes sense in practice. **[Slide N]** refers to `slides.pdf`. Skip slide 4 (the model formula); the video doesn't need specifications. Speaker split is a suggestion. Timings assume ~130 words/min plus a pause per slide.

---

**[Slide 1, title] Speaker 1 — the problem**
Hi, we're [names]. Picture a company garage where seventy employees plug in their electric cars every morning. If every car charges at full speed on arrival, power demand spikes, and the company must build and pay for that one spike. Our question: how much smaller can that spike be, while everyone still drives home charged?

**[Slide 2, the problem] Speaker 1**
The opportunity: a typical car sits seven to nine hours but needs only a couple of hours of charging.

**[Slide 3, data] Speaker 2 — the data**
We used real data from a NASA JPL parking garage: about three hundred weekdays and twenty thousand charging sessions. It's messy in human ways. When drivers tell the app when they'll leave, they're off by more than two hours forty percent of the time, and a third leave earlier than they said. They ask for more energy than they take. And every other Friday the garage is half empty.

**[Slide 5, perfect information] Speaker 2 — the method, briefly**
We built an optimization model that decides how fast each car charges every fifteen minutes, keeping the site's peak as low as possible while every car gets its energy and keeps up a minimum charging pace. If you knew the whole day in advance, the peak would drop from 210 kilowatts to 86, nearly sixty percent, on essentially every day.

**[Slides 6–7, under uncertainty] Speaker 3 — what we tried**
But no operator knows the future. So we replayed every day realistically, using only what an operator would know at that moment, learned from past weeks. We tried several strategies. First, trust what drivers type in. Second, a robust version that plans for drivers leaving earlier than usual. Third, an adaptive version that looks at how the rest of the day went on recent weeks, to leave room for cars that haven't arrived yet. We even let it lean on the recent days that looked most like today, but that barely changed anything: by eight a.m. the garage is already full. And we varied how often to re-plan: every fifteen minutes, every hour, or just once a day.

**[Slides 8–9, what we learned] Speaker 3 — results and insights**
Three lessons. First, trusting driver inputs backfires: the optimizer postpones charging, people leave early, and eleven percent of the energy never gets delivered. Second, robustness and adaptivity repair most of that, and re-planning often matters: re-planning only once an hour is clearly worse. Third, and most surprising: the best strategy is the simplest to run. Once a day, look at the same weekday over the last four weeks, choose a power cap with a two-stage stochastic model, then simply share that cap fairly among whoever is plugged in.

**[Slide 12, recommendations] Speaker 1 — why this is a good solution in practice**
Why would an operator trust this? It needs **less than half the power capacity** of uncontrolled charging: a cap around 93 kilowatts instead of a 214-kilowatt peak. Eighty-seven percent of drivers leave fully charged, and the rest still get about eighty percent of what they took before. It doesn't depend on drivers typing accurate departure times, which we showed are unreliable. It's fair and easy to explain: everyone plugged in gets an equal share. It's cheap to run: one number per day, learned from recent weeks. And if the operator wants fewer shortfalls, there's a single knob: raise the cap a little.

**[Slide 10, the monthly cap] Speaker 2 — the takeaway**
The same idea sizes the monthly contract: planning for an average day falls short seventy percent of the time; our two-stage plan almost never does. Our takeaway: under real-world uncertainty, the value of optimization is in planning the right capacity from history, not in micro-managing every car. Thanks for watching!

---

### Recording checklist
- Export as **.mp4**; keep it under 5:00.
- Put the video link on the report's first page (`author:` field in `report.md`).
- Figures to show while talking: slide 5 (every-weekday dots), slide 7 (all policies on one chart), slide 9 (re-planning cadence).
