/**
 * Ours (Voice lab only): the lab keeps its own saved settings. Every key the app stores in the browser gets "lab:" in front,
 * so experiments here never change what the Voice tab remembers (both tabs are on the same address).
 * Imported first in main.tsx, before anything reads or writes.
 */
const own = (k: string) => "lab:" + k;
const get = Storage.prototype.getItem, set = Storage.prototype.setItem, remove = Storage.prototype.removeItem;
Storage.prototype.getItem = function (k: string) { return get.call(this, own(k)); };
Storage.prototype.setItem = function (k: string, v: string) { set.call(this, own(k), v); };
Storage.prototype.removeItem = function (k: string) { remove.call(this, own(k)); };
