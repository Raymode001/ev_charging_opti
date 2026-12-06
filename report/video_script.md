# Video script: "Charging Under Uncertainty" — executive pitch (limit 5:00)

Follows the professor's guidance: an executive pitch with problem → data → method (briefly, no specifications) → what we tried → results and insights → why the solution makes sense in practice. **[Slide N]** refers to `presentation/charging_under_uncertainty_video.pdf`, whose order follows this script. **[Artifact]** segments are a screen recording of our interactive artifact (https://claude.ai/artifact/7YCdTyUDZhvHvGg3ETaZbH). *Italic brackets* are on-screen actions, not spoken. Speaker split is a suggestion. Timings assume ~130 words/min; the demo segments are slower to leave time for clicks.

**Honesty rule for the demo:** the Nominal, Robust and Adaptive tabs run *simulated* days built from the statistics we measured, so their numbers change from day to day. Quote numbers only from the Findings tab (real results, 297 weekdays) or the slides.

---

**[0:00–0:27 · Slides 1–2, title and problem] Speaker 1 — the problem**
Hi, we're Alex, Janhavi and Raymond. Picture a company garage where seventy employees plug in their electric cars every morning. If every car charges at full speed on arrival, power demand spikes, and the company must build and pay for that one spike. Our question: how much smaller can that spike be, while everyone still drives home charged?

**[0:27–0:52 · Slide 3, data] Speaker 2 — the data**
We used real data from a NASA JPL garage: about three hundred weekdays and twenty thousand charging sessions. It's messy in human ways. Drivers' stated departure times are off by more than two hours forty percent of the time, a third leave earlier than they said, and every other Friday the garage is half empty.

**[0:52–1:30 · Artifact, Nominal tab (fallback: slide 4)] Speaker 2 — the method, briefly**
*[Simulated weekday: Busy. The "Site power over the day" chart is on screen.]*
Here's our interactive tool on a simulated busy day. In gray, uncontrolled charging: the morning spike. In blue, our optimization model, which decides how fast each car charges every fifteen minutes. This gives the same energy but a much smaller peak, because cars sit seven to nine hours but need only a couple of hours of charging.
*[Toggle "6 A minimum rate" Off, then On.]*
It also guarantees every car a minimum charging pace. On the real data, if we knew the whole day in advance as an oracle, the peak would drop from 210 kilowatts to 86: nearly sixty percent.

**[1:30–2:15 · Artifact, Robust tab (fallback: slides 5–6)] Speaker 3 — what we tried**
But no operator knows the future. So we replayed all 297 real days using only what an operator would know at each moment.
*[Preset "None".]*
First, trust what drivers type in. The optimizer postpones charging, people leave early, and energy goes undelivered.
*[Preset "Departures + energy", then drag "Protection level Γ" from 0 to 1.5.]*
Second, robust optimization: plan for drivers leaving earlier and needing more. Undelivered energy falls, but the peak climbs. That's the price of robustness.
Third, an adaptive version learns from how the rest of the day went on recent weeks, to leave room for cars that haven't arrived yet.

**[2:15–2:50 · Artifact, Adaptive tab, "Day-ahead cap" (fallback: slides 7–8)] Speaker 3 — the strategy that won**
The winner is the simplest to run. At three a.m., a two-stage model looks at the same weekday over the last four weeks and commits to one power cap.
*[Drag the stage 1 cap slider low, then high; the scenario panels update.]*
Too low, and cars go home short. Too high, and we pay for capacity we never use.
*[Click "Use the two-stage optimum".]*
The model picks the balance. During the day, the cap is simply shared equally among the cars plugged in.

**[2:50–3:35 · Artifact, Findings tab (fallback: slide 9)] Speaker 1 — results on the real data**
*[Hover the points on "Every policy on one chart".]*
Here's how it played out on the real 297 days. Trusting drivers left eleven percent of the energy undelivered. Robust and adaptive versions repair most of that. The daily cap reaches 91 kilowatts with under five percent unmet on the median day, better than equal sharing even with a cap chosen in hindsight.
*[Scroll to "Re-plan every 15 minutes, not every hour".]*
Re-planning only once an hour costs five to thirteen kilowatts of peak.
*[Scroll up to "A year of weekday peaks" and hover across it.]*
And across the whole year, the learned cap stays in a narrow band just above the perfect-information peak.

**[3:35–4:15 · Slide 10, recommendations] Speaker 1 — why this is a good solution in practice**
Why would an operator trust this? It needs less than half the power capacity of uncontrolled charging: a cap around 93 kilowatts instead of a 214-kilowatt peak. Eighty-seven percent of charging sessions end fully charged, and the rest still get about eighty percent of their energy. It doesn't depend on drivers' departure times. It's fair, cheap to run, and has a single knob: raise the cap for fewer shortfalls.

**[4:15–4:40 · Slide 11, the monthly cap] Speaker 2 — the takeaway**
The same idea sizes the monthly power contract: planning for an average day falls short seventy percent of the time; our two-stage plan, under five percent. Our takeaway: under real uncertainty, optimization pays off by planning the right capacity from history, not by micro-managing every car. Thanks for watching!

---

### Recording checklist
- Export as **.mp4**; keep it under 5:00 (the script targets about 4:40).
- Put the video link on the report's first page (`author:` field in `report.md`).
- **Before recording the artifact:** open each tab once so the simulator has solved the day (the Robust and Adaptive tabs take a few seconds the first time). Keep "Simulated weekday: Busy" and "Re-plan every: 15 min" throughout, so the demo matches what you say.
- Record the artifact full screen at 1080p, zoomed so chart labels are readable. Move the cursor slowly; pause on each hover tooltip for about a second.
- If a simulated day looks odd (for example, robust barely changes anything), press "New random day" before recording, never mid-take.
- `presentation/charging_under_uncertainty_video.pdf` follows this order: slides 1–3, then slides 4–9 match the four artifact segments (use them if the live demo fails), then slides 10–11. The beamer `slides.pdf` has the same flow (demo slides 4–7) plus backup slides.

---

<details>
<summary><b>Previous script (slides only, no artifact demo; slide numbers refer to the old deck order)</b></summary>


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

</details>
