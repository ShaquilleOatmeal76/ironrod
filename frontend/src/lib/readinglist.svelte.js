// Bumped whenever the reading list changes, so every "read this week" button
// on the page (top and bottom of a talk) shows the same thing.
export const readingList = $state({ version: 0 });
export const changed = () => readingList.version++;
