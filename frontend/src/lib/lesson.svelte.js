// "Study this week's lesson": the lesson's chapters and talks as one list you
// move through with Next / Prev, checking things off as you go. The active
// lesson is kept on this device; what's checked off is saved to your account.

import { goto } from '$app/navigation';
import { api } from '#lib/api.js';
import { quietly } from '#lib/trail.svelte.js';

const KEY = 'ironrod:lesson';

/** @typedef {{ key: string, kind: string, title: string, sub: string|null, href: string, external: boolean, done: boolean }} Item */

export const lesson = $state({
	/** @type {{ docId: number, title: string, items: Item[], index: number } | null} */
	active: load()
});

function load() {
	try {
		return JSON.parse(localStorage.getItem(KEY) || 'null');
	} catch {
		return null;
	}
}
function save() {
	try {
		if (lesson.active) localStorage.setItem(KEY, JSON.stringify(lesson.active));
		else localStorage.removeItem(KEY);
	} catch {
		/* storage off */
	}
}

/** Which item a page is ("/read/ot/micah/3", "/doc/12"), or -1. */
export function itemIndex(path) {
	const items = lesson.active?.items ?? [];
	return items.findIndex((i) => !i.external && i.href === path);
}

/** Start (or switch to) a lesson, optionally jumping to one of its items. */
export function startLesson(plan, index = null) {
	lesson.active = { docId: plan.doc_id, title: plan.title, items: plan.items, index: 0 };
	save();
	if (index != null) go(index);
}

/** Refresh the checkmarks from the server (another device may have changed them). */
export async function syncLesson() {
	if (!lesson.active) return;
	try {
		const plan = await api.lessonPlan(lesson.active.docId);
		lesson.active.items = plan.items;
		lesson.active.title = plan.title;
		save();
	} catch {
		lesson.active = null; // the lesson was deleted
		save();
	}
}

export function setPlan(plan) {
	if (lesson.active?.docId === plan.doc_id) {
		lesson.active.items = plan.items;
		save();
	}
}

export async function setDone(index, done) {
	const a = lesson.active;
	if (!a) return;
	const item = a.items[index];
	item.done = done; // show it now
	save();
	try {
		const plan = await api.lessonDone(a.docId, item.key, done);
		setPlan(plan);
	} catch {
		/* offline: it'll sync next time */
	}
}

/** Go to item i: pages open here, Church-site talks open in a new tab. */
export function go(i) {
	const a = lesson.active;
	if (!a || i < 0 || i >= a.items.length) return;
	a.index = i;
	save();
	const item = a.items[i];
	if (item.external) {
		window.open(item.href, '_blank', 'noopener');
		if (!item.done) setDone(i, true);
		return;
	}
	quietly();
	goto(item.href);
}

/** Next: checks off where you are, then moves on. */
export function next(from) {
	const a = lesson.active;
	if (!a) return;
	if (from >= 0 && !a.items[from].done) setDone(from, true);
	go(from + 1);
}

export function endLesson() {
	lesson.active = null;
	save();
}
