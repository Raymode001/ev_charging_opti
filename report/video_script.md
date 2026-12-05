# Video script: "Charging Under Uncertainty" (about 4:17; limit 5:00)

Audience: general (non-specialists). About 487 spoken words; timings assume ~130 words/min plus a pause per slide. **[Slide N]** refers to `slides.pdf`. Speaker split is a suggestion. Times are cumulative.

---

**[Slide 1, title] (0:00–0:19) Speaker 1**
Hi, we're [names]. Our question: when everyone at work plugs in their electric car at once, how do we keep the building's power from spiking, without leaving anyone with a flat battery?

**[Slide 2, the problem] (0:19–0:50) Speaker 1**
A garage has to be built, and pay, for its single highest moment of power use. If every car charges at full speed the moment it arrives, the morning arrivals pile into one big spike. But a typical car stays parked seven to nine hours and needs only a couple of hours of charging. That slack is the opportunity.

**[Slide 3, data] (0:50–1:23) Speaker 2**
We used real data from a NASA JPL garage: almost three hundred weekdays, about sixty-five cars a day. And the data is messy in human ways. When drivers say when they'll leave, they're off by more than two hours forty percent of the time. They ask for far more energy than they take. And every other Friday the garage is half empty.

**[Slides 4–5, model and perfect information] (1:23–2:03) Speaker 2**
We split the day into fifteen-minute slots and wrote an optimization model that decides how fast each car charges. It minimizes the peak, makes sure every car gets its energy, and guarantees every car keeps up with a minimum charging pace from the moment it plugs in. If you knew the whole day in advance, the peak drops from 210 kilowatts to 86, about 58 percent lower. In this chart every dot is one day, and the ranking holds on 296 days out of 297.

**[Slides 6–8, the catch and the surprise] (2:03–2:53) Speaker 3**
But nobody knows the future. So we replayed every day realistically: the scheduler only sees cars that have already arrived and what drivers told it, and then reality happens. A straightforward optimizer that trusts drivers left about eleven percent of the energy undelivered, because it postpones charging, and people who leave early go home short. Robust optimization fixes most of that by planning for drivers leaving earlier than usual, at the cost of a higher peak. Adaptive optimization looks at how the rest of the day went on recent weeks and leaves room for cars that will probably still arrive.

**[Slide 9, re-planning cadence] (2:53–3:08) Speaker 3**
We also asked how often to re-plan. Once an hour is clearly worse than every fifteen minutes: late arrivals wait and early departures are missed.

**[Slides 8 and 10, the best policy and the monthly cap] (3:08–3:52) Speaker 1**
The surprise winner plans once a day. Each morning it looks at the last four same weekdays, picks a power cap with a two-stage stochastic model, and then simply shares that cap fairly among the cars. It got within five kilowatts of perfect foresight, with under five percent of energy undelivered, beating even an equal split with a cap chosen in hindsight. The same idea sizes the monthly contract: planning for an average day falls short seventy percent of the time; our two-stage cap almost never does.

**[Slide 12, recommendations] (3:52–4:17) Speaker 2**
So our advice to a site operator: don't trust an optimizer that blindly believes driver inputs. Use your history to set the day's power cap, share it fairly, and if you optimize in real time, build in robustness and re-plan often. Thanks for watching!

---

### Recording checklist
- Export as **.mp4**; keep it under 5:00.
- Put the video link on the report's first page (`author:` field in `report.md`).
