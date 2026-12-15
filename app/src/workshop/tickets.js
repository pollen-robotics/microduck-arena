// One training as a ticket on its challenge's wall: its state, where it runs, how far it is, a bar per
// checkpoint (the higher, the faster), its best, whether it is published — and Stop while it runs.
// The job page draws its checkpoints with the same bars.

import { el } from "./dom.js";
import { jobHref } from "./routes.js";

const STICKERS = {
  starting: ["Starting", "sticker-lime"], running: ["Training", "sticker-lime"],
  done: ["Done", "sticker-paper"], stopped: ["Stopped", "sticker-paper"], failed: ["Failed", "sticker-magenta"],
};
const WHERE = { "hf-jobs": "HF Jobs · L4", local: "This machine" };

export const seconds = (s) => `${s.toFixed(2)} s`;

// The tug's rating is centimetres of string won, a room's score its points: the higher, the stronger.
// Elsewhere the lower, the faster.
const strongest = (metric) => metric === "mean_ground_cm" || metric === "mean_tidy_points";

// A room's checkpoint counts the points its seeds scored, whether or not one tidied all five.
const counts = (c, metric) => c.seeds_finished > 0 || metric === "mean_tidy_points";

/** A checkpoint's score in its event's unit: "10.0 cm", "18.48 pts", or seconds. */
export const measure = (value, metric) => {
  if (metric === "mean_tidy_points") return `${value.toFixed(2)} pts`;
  return strongest(metric) ? `${value.toFixed(1)} cm` : seconds(value);
};

function describe(c, metric) {
  if (c.status === "queued") return `Checkpoint ${c.n}: not evaluated yet`;
  if (c.status === "failed") return `Checkpoint ${c.n}: could not be evaluated`;
  if (!counts(c, metric)) return `Checkpoint ${c.n}: no seed finishes`;
  return `Checkpoint ${c.n}: ${measure(c.score, metric)}, ${c.seeds_finished}/${c.seeds_total} seeds`;
}

/** A bar per checkpoint, as tall as its score against the best one (a tug's or a room's, from its worst to its best); `future` adds the empty slots still to come. */
export function bars(checkpoints, best, { future = [], onPick = null, metric } = {}) {
  const scores = checkpoints.filter((c) => c.status === "evaluated" && counts(c, metric)).map((c) => c.score);
  const top = strongest(metric) ? Math.max(...scores) : Math.min(...scores);
  const low = Math.min(...scores);
  const row = el("div", "bars");
  for (const c of checkpoints) {
    const bar = el("i");
    if (c.status === "queued") bar.className = "queued";
    else if (c.status === "failed") bar.className = "failed";
    else if (!counts(c, metric)) bar.className = "dnf";
    else {
      const height = !strongest(metric) ? Math.max(6, Math.round((top / c.score) * 100))
        : top === low ? 100 : Math.round(6 + (94 * (c.score - low)) / (top - low));
      bar.style.height = `${height}%`;
      if (c.n === best) bar.className = "best";
    }
    bar.title = describe(c, metric);
    if (onPick && c.status !== "queued") {
      bar.tabIndex = 0;
      bar.setAttribute("role", "button");
      bar.addEventListener("click", () => onPick(c.n));
      bar.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onPick(c.n);
        }
      });
    }
    row.append(bar);
  }
  for (const n of future) {
    const slot = el("span", "slot");
    slot.title = `Checkpoint ${n}: not saved yet`;
    row.append(slot);
  }
  return row;
}

/** The ticket's line about its checkpoints: its best, or what it is waiting for. */
export function summary(ticket, voted, metric) {
  const line = el("p", "ticket__line");
  const rows = ticket.checkpoints;
  const best = rows.find((c) => c.n === ticket.best);
  if (!voted && best) {
    line.append(`Best: checkpoint ${best.n} · `, el("b", "", measure(best.score, metric)), ` · ${best.seeds_finished}/${best.seeds_total}`);
    return line;
  }
  line.classList.add("ticket__muted");
  const queued = rows.filter((c) => c.status === "queued").length;
  if (!rows.length) line.textContent = ticket.state === "failed" ? "Stopped with an error. Open it for the whole output." : "No checkpoint yet.";
  else if (queued) line.textContent = `Evaluating checkpoints: ${rows.length - queued} of ${rows.length} done.`;
  else line.textContent = voted ? `${rows.length} checkpoints evaluated: pick one to publish.` : "No checkpoint finishes yet.";
  return line;
}

/** "entered on sprint-2m: 4.892 s (5/5 seeds) at 0.55 m/s" → "4.89 s"; "entered on tug-of-war: a -15.2 cm rating → …" → "-15.2 cm". */
export function officialTime(entered) {
  const found = /: (?:a )?(-?[\d.]+) (s|cm)\b/.exec(entered ?? "");
  return found ? measure(Number(found[1]), found[2] === "cm" ? "mean_ground_cm" : "time") : entered;
}

export function progress({ done, total }) {
  const bar = el("div", "progress");
  const fill = el("i");
  fill.style.width = `${Math.min(100, Math.round((done / total) * 100))}%`;
  bar.append(fill, el("span", "", `${done} / ${total}`));
  return bar;
}

/** Asks before stopping a training, saying what is lost. */
export function confirmStop(ticket) {
  const lost = ticket.where === "hf-jobs" ? "A stopped Hugging Face job cannot be resumed." : "It cannot be resumed.";
  return window.confirm(`Stop ${ticket.name}? ${lost}`);
}

/** Stop, on a running ticket: confirmed, and once pressed it waits for its answer (a second press asks nothing). */
function stopButton(current, onStop) {
  // A span, not a button: the whole card is a link, and a button may not sit inside one.
  const stop = el("span", "quiet ticket__stop", "Stop");
  stop.setAttribute("role", "button");
  stop.tabIndex = 0;
  const ask = async (e) => {
    e.preventDefault();
    e.stopPropagation();
    const ticket = current();
    if (stop.getAttribute("aria-disabled") === "true" || !confirmStop(ticket)) return;
    stop.setAttribute("aria-disabled", "true");
    try {
      await onStop(ticket.id);
    } finally {
      stop.removeAttribute("aria-disabled");
    }
  };
  stop.addEventListener("click", ask);
  stop.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") ask(e);
  });
  return stop;
}

/**
 * A ticket's card, updated in place as its training moves: the card and its Stop are never replaced
 * nor moved (either would drop the focus, or a press under way); only what is drawn beside the Stop is.
 */
export function ticketCard(first, { event, voted, metric, onStop }) {
  const card = el("a", "ticket");
  card.href = jobHref(event, first.id);
  const content = el("div", "ticket__content");
  card.append(el("span", "flyer-tape"), content);
  let ticket = null;
  let shown = null; // the ticket as last drawn: the same answer draws nothing
  let stop = null;

  function update(next) {
    const answer = JSON.stringify(next);
    if (answer === shown) return;
    ticket = next;
    shown = answer;
    const running = ticket.state === "starting" || ticket.state === "running";
    card.classList.toggle("ticket--running", running);
    card.classList.toggle("ticket--failed", ticket.state === "failed");
    const [word, colour] = STICKERS[ticket.state];
    const top = el("div", "ticket__top");
    top.append(el("span", `sticker ${colour}`, word), el("span", "mono-label", WHERE[ticket.where] ?? "From a shell"));
    content.replaceChildren(top, el("h4", "ticket__name", ticket.name));
    if (running && ticket.progress) content.append(progress(ticket.progress));
    if (ticket.checkpoints.length) content.append(bars(ticket.checkpoints, voted ? null : ticket.best, { metric }));
    content.append(summary(ticket, voted, metric), ticket.published
      ? el("p", "ticket__pub ticket__pub--yes", voted ? "★ Published"
          : `★ Published · ${officialTime(ticket.published.entered)} on the Arena`)
      : el("p", "ticket__pub", "Not published"));
    if (running && !stop) {
      stop = stopButton(() => ticket, onStop);
      card.append(stop);
    } else if (!running && stop) {
      stop.remove();
      stop = null;
    }
  }

  update(first);
  return { el: card, update };
}
