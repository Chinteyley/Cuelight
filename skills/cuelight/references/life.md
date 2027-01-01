# Life: the detail pass and the review that forces it

A film can be sharp, on the beat and full of movement and still feel made by nobody. The usual cause: **the hero acts in front of a world that never finds out.** In films people keep, everything that is touched changes, somebody notices, and the mark is still there in the next shot.

Run this after the big moves work and before the final render. Leave as much time for it as the shots took.

## Before any shot: who is it?

Three words for the hero and a list of what it never does ("greedy, proud, clumsy; never sits politely, never smiles at us for free"). Throw takes away by "is it still *them*?", not by "is it clean?". Then one line for what it wants, what taking it costs, and what it gives up at the end. A second character who receives one small kindness moves people more than one cute character alone.

## Before any detail: can a stranger retell it?

A film with 68 cuts in 28 seconds and ten projects measured perfectly and lost its owner's audience: "too fast for normal person, they won't understand what's going on at all". Pace is judged by someone who has never seen the thing.

- Write the one or two sentences a stranger should tell a friend afterwards. Cut every event that isn't in them.
- One shot, one thing. At least 1 second, most 1.5 to 2.5. At most three quick accents in the whole film.
- Show the thing whole for about 0.7 s, then one action, then the result for about 0.7 s.
- Moves stay snappy, the story slows down. Energy comes from acting and a travelling camera, not from cuts.
- Too much in it? Make it longer or take something out. Never shorten everything.
- **Test:** give two frames a second, without sound or explanation, to somebody (or a fresh agent) who knows nothing, and ask what happens. A scene they get wrong is wrong.

## Ten laws, each with a yes or no test

Frames here are at 60 a second. In a shot drawn at 24, multiply by 0.4 and use at least one; a heavy thing takes 2 or 3 there (`mascot.md`, "Hands, arms and pulling"). `meter` counts the film's own frames.

1. **Touch, then effect.** Contact is visible, the thing dents or moves 1-3 frames later, then the flash. *Is there a frame where they touch and no effect shows yet?*
2. **The thing answers** in its own way: topples, dodges, sulks. *Hide the hero: can you still see something was hit?*
3. **The next beat is the face.** *Is it different 12 frames after the hit from 4 before?* A stiff toy with one fixed face (`mascot.md`) answers with a turn of the whole body or a dead stop, and skips law 4.
4. **Ear, eyes, head, body**, a few frames apart. The gap is the thought. When something hits the hero: body, head, eyes. After a stop, the small parts arrive late. *Is there a frame where only the eyes have moved?*
5. **The eye does not travel.** Eyes need 12-18 frames after a cut to find a new place, so keep what we follow within 0.15 of the frame width over the cut, or let something fly there first.
6. **First and last frames are posters.** They are what the viewer keeps. No empty set, no half gesture.
7. **A hold thinks, or it stops dead.** A thinking hold has one living part and one small decision at an uneven moment. *Can you say what it is thinking?* A deadpan stop has nothing, no blink, no breath, no camera, for at least half a second after he has settled. *Did you plan which kind each hold is?* `meter` lists still runs of 20 frames or more: each should be one you planned. Count a shorter stop yourself, from the frame he has settled on.
8. **Uneven on purpose.** Clusters of 3 + 1 + 1, both arms with different jobs, small repeats 9, 11, 10, 12 frames apart. Cuts and big hits stay exact.
9. **The camera is a little late:** it follows where the subject was 4-7 frames ago and overshoots slightly.
10. **Then strip.** Take out a third of what you added. *At 100 px wide, is there one place to look first?*

## Four things to plan over the whole film

- **Marks.** One list of what each thing carries: dirt, scratches, a torn ear, a crooked word. Born at a frame, worn off at a frame, or never. A pure function of the frame that every scene reads. One mark is already there in frame 0 and is only understood the second time.
- **Quiet.** A big hit is bought with less, not with nothing. The song keeps playing and moves further away (softer, duller) over about half a second, and comes back as slowly. Cutting it to zero and slamming it back is heard as a mistake (a client: "too fast to silence then loud"). At most one real silence in a film, reached by letting a last chord ring out, never by a cut. The picture keeps going.
- **Somebody in the background** with one want and three visits.
- **The button.** After the name, when the viewer relaxes, one more thing happens, and it runs into frame 0.

## The first 1.6 seconds

A feed viewer gives about that long. Something that can't be undone, or that changes the whole picture, happens before frame 95. People stay because joy *rises*, so the opening is not already at full volume.

## Buy the pauses

Before polishing, make a table: moment, frames, frames that stand still. Take time from walking, repeats and the end card, and give it to the joke and the face after it. When two rounds leave the film where it was and no cue has moved, the timing is the fault: open it.

## The pass

Loop the shot ten times and only write. Rank the faults. Fix the top three. Loop again. Never fix while looking.

| Round | Look at | Done when |
|---|---|---|
| Broken | feet, joins, shadows, outline, far eye, words over eyes | no fault in a strip of every second frame |
| Main thing | silhouette, eye path, timing; delete before adding | muted and 100 px wide, a stranger can say what happened |
| Actor | laws 3, 4, 7 | the face has a name; eyes lead; one part is late. A stiff toy: every pose reads as an outline and stands still |
| World | laws 1, 2 and the marks | every contact has an answer |
| Gift, then strip | one thing nobody asked for; then remove a third | you would miss what is left |
| Pause | big stills, below | every page has its line on the list, and every fault on it is repaired or accepted by the owner |

Most notes should be about *when* something happens, not how it looks.

### Pause on it before the owner does

Small drafts hide the faults an owner finds: they watch on a phone, stop anywhere and send a picture.

```bash
engine/life/pause out.mp4 /tmp/pause-1 --also 120,130-136   # every half second, plus every held pose (120) and three frames either side of each contact (130-136)
```

Open every page. On each still look at six places: feet and hem, shoulder and sleeve, collar, the face with both eyes, each hand, each thing that is touched. Ask of each: **would somebody draw a circle round this?** A page with nothing on it gets the line "nothing". Where a page leaves you unsure, crop the finished frame.

### When the owner sends a picture

One bad frame is a kind of fault. Name the kind, find what causes it, repair it there, then search every shot and every film of the series for the same kind. Answer with their exact frame, before beside after, and the other places you repaired.

After any repair, check that nothing outside it changed. Compare the drawn frames; a saved film smears a change over the frames beside it:

```bash
engine/life/changed drawn/ before/ --allow 100-160   # which frames differ or are missing, how much, where, and a picture of it; it also names those that changed too little to count
```

## The review

Models and tired people are nearly blind to time, and a group that discusses drifts to "mostly good". So measure time first, keep the reviewers apart, never average, and use fresh ones every round.

```bash
engine/life/meter out.mp4     # dead stretches, shot lengths, silences, and posters.png: the frames either side of every cut
```

Open `posters.png`: it shows in one look which cuts throw the eye across the frame and which shots start on nothing.

| Reviewer (one fresh agent each, no brief from the others) | Sees | Must hand in |
|---|---|---|
| **Stranger** | one sheet at phone width, never the plan | what does it want, does it get it, where did you stop caring: three sentences and a frame number |
| **Frame reader** | 12 frames around each hit | which frame is the touch, which the effect, what changed on the face, or "never touches" |
| **Keeper** | the shots in order, six frames each, and the three words | would *this* character do this, what does it carry from the last shot, does he have the same limbs and clothes in the last frame of one row and the first of the next |
| **Rival** | our beat and the same kind of beat from a film the owner loves, unlabelled, in both orders | one pick; "both good" isn't accepted; a pick that flips counts as a loss |

```bash
engine/life/review out.mp4 /tmp/review --hits 55,100,168 --rival loved.mp4 --beats 'opening:0-99:0-99,the name:1320-1600:1446-1660'
```

That makes one folder of pictures for each reviewer; give each only its own. Two of the frame reader's strips have three frames reversed (`key.json` says which): a reader who misses both is dropped. The rival pairs come twice with the sides swapped.

Take the rival seriously. On the first film it was tried on, everybody liked the shots one by one, and the rival still picked the older film in five of seven beats and said why: no total, no held picture, a line that described the feeling instead of having it.

Then one director decides, alone: **kill, fix or keep** for each shot, with a reason under 15 words. Each round kills at least one thing. A fact ("never touches", "nothing carried") blocks a shot however many people like it. The owner sees two versions of the one shot that couldn't be settled, never a list of twelve.

- **A fault that was written down stays open.** "Quick at full speed", "same as before" and "better than it was" close nothing. It ends repaired, or accepted by the owner, who was shown the frame. A note like "the sleeve is long here and short in the next shot" is the next thing the owner writes about.
- **Misread twice: draw three ways.** Count misreadings per moment. At the second, stop polishing and draw three stagings that differ in camera, body or prop. Put them beside the present one, named by letters. Fresh viewers say in one sentence what happens; the surest wins, on a tie the funnier.
- **After round two, compare instead of scoring.** Scores wander by half a point for nothing. Give three fresh judges the old and the new film as A and B, in different orders: which is better, where is the loser better, what got worse. Put those places back. Two rounds without a win: open the timing if no cue has moved yet ("Buy the pauses"), otherwise stop.
- **A film is as good as its worst move.** Cut out the four to six moves the story hangs on and have each judged alone, beside another way of doing it. The next round belongs to the lowest. A good average hides a bad move, and the bad move is what people write about.

## Stop doing

- Small text, walls of code or terminal logs, kicker pills, explanatory subtitles, footnotes, or multi-box grids that make the viewer scan their eyes across the frame (`type.md`, "One glance").
- A star, rays or speed lines over a touch that never happens.
- One loop mirrored left and right as if it were a new shot.
- Showing the hero the same sweet face in every scene, or the back of its head when it feels something.
- Starting a scene after the interesting part.
- Solving stiffness with speed, or judging by how much the picture changes: a stare, a hole and a held paw all score zero and are what a film without soul is missing.
- Fading out.
- A loose hand that pushes, gives or points. Stage the moment without it first. If it stays, show whose it is, inside the picture or in the shot before.
