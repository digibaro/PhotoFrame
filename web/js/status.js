// The screen with the status of the Pi and its connections.
import { $, api, app, element, label, problem, t } from "./common.js";

// Each line: [title, text, how it is: true (good), "fair", false (bad) or null (no colour)]
function facts(status) {
  const state = app.state, titles = t.facts;
  const gigabytes = (bytes) => Math.round(bytes / 1e9);
  const reached = (ok) => (ok ? t.reachable : t.unreachable);
  const on = state.groups.filter((group) => group.on);
  const wrong = on.find((group) => problem(group) && group.status !== "no photos yet");
  const started = new Date(Date.now() - status.running * 1000);
  return [
    [titles.version, $("#splash p").textContent, null],
    ...status.servers.map((server) => [`${titles.server} ${server.name}`, reached(server.ok), server.ok]),
    [titles.internet, reached(status.internet), status.internet],
    [titles.groups, wrong ? `${label(wrong)}: ${problem(wrong)}` : t.groupsOn(on.length), !wrong],
    [titles.address, status.address || t.noNetwork, status.address ? null : false],
    ...wifiFacts(status.wifi, status.address),
    temperatureFact(status.temperature),
    [titles.power, status.power_ok === null ? t.unknown : status.power_ok ? t.good : t.weak, status.power_ok],
    [titles.disk, t.diskFree(gigabytes(status.disk_free), gigabytes(status.disk_total)), status.disk_free > 2e9],
    [titles.memory, `${status.memory_free}%`, status.memory_free >= 10],
    [titles.clock, state.clock_ok ? t.checked : t.unchecked, state.clock_ok],
    [titles.stored, state.store ? `${state.stored} / ${state.store}` : t.none, null],
    [titles.running, started.toLocaleString(t.locale,
      { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }), null],
  ];
}

function wifiFacts(wifi, address) {
  if (!wifi) return [[t.facts.wifi, t.wifi.none, address ? null : false], [t.facts.channel, "–", null]];
  const colour = { good: true, average: "fair", bad: false }[wifi.level];
  return [
    [t.facts.wifi, `${t.wifi[wifi.level]} (${wifi.dbm} dBm)`, colour],
    [t.facts.channel, `${wifi.channel} (${Number(wifi.band).toLocaleString(t.locale)} GHz)`, null],
  ];
}

function temperatureFact(degrees) {
  if (degrees === null) return [t.facts.temperature, t.unknown, null];
  const hot = degrees >= 80;
  return [t.facts.temperature, `${Math.round(degrees)} °C${hot ? ` · ${t.warm}` : ""}`, !hot];
}

function drawStatus(status) {
  const lines = status ? facts(status) : [["", t.checking, null]];
  $("#facts").replaceChildren(...lines.slice(0, 16).map(([title, text, how]) => {
    const row = element("div");
    const colour = how === null ? "" : how === "fair" ? "fair" : how ? "good" : "bad";
    row.append(element("dt", title), element("dd", text, colour));
    return row;
  }));
}

export async function getStatus() {
  const status = await api("/api/status");
  if (app.view === "status") drawStatus(status);
}

export function openStatus() {
  drawStatus(null);
  getStatus().catch(() => {});
}
