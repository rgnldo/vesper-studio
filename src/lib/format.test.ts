import { describe, expect, it } from "vitest";
import {
  basename,
  filterBySearch,
  formatDuration,
  minutesToSeconds,
  secondsToMinutes,
  themeDiff,
} from "./format";

describe("formatDuration", () => {
  it("formata segundos, minutos e horas", () => {
    expect(formatDuration(45)).toBe("45 s");
    expect(formatDuration(90)).toBe("1 min 30 s");
    expect(formatDuration(1800)).toBe("30 min");
    expect(formatDuration(5400)).toBe("1 h 30 min");
    expect(formatDuration(3600)).toBe("1 h");
    expect(formatDuration(Number.NaN)).toBe("0 s");
  });
});

describe("themeDiff", () => {
  it("devolve só os campos alterados", () => {
    const current = { gtk_theme: "Adwaita", shell_theme: "", color_scheme: "default", accent_color: "slate" };
    const draft = { gtk_theme: "Vesper Nord", shell_theme: "Vesper Nord", color_scheme: "prefer-dark", accent_color: "slate" };
    expect(themeDiff(current, draft)).toEqual({
      gtk_theme: "Vesper Nord",
      shell_theme: "Vesper Nord",
      color_scheme: "prefer-dark",
    });
  });

  it("é vazio quando nada mudou", () => {
    const same = { gtk_theme: "Adwaita", shell_theme: "" };
    expect(themeDiff(same, { ...same })).toEqual({});
  });
});

describe("rotação (minutos e segundos)", () => {
  it("converte com mínimo de 60 s", () => {
    expect(minutesToSeconds("30")).toBe(1800);
    expect(minutesToSeconds("0.1")).toBe(60);
    expect(minutesToSeconds("abc", 15)).toBe(900);
    expect(minutesToSeconds(10)).toBe(600);
  });

  it("converte segundos em minutos", () => {
    expect(secondsToMinutes(1800)).toBe(30);
    expect(secondsToMinutes(90)).toBe(1.5);
    expect(secondsToMinutes(0)).toBe(30);
  });
});

describe("filterBySearch e basename", () => {
  const items = [
    { name: "Aarngiri - Digital Love Of City.jpg", folder: "Imagens/Wallpapers/Aura", path: "/x/a.jpg" },
    { name: "wallhaven_po5y9j.jpg", folder: "Imagens/Wallpapers/Aura", path: "/x/b.jpg" },
    { name: "praia.webm", folder: "Vídeos", path: "/x/praia.webm" },
  ];

  it("filtra por nome e por pasta sem diferenciar maiúsculas", () => {
    expect(filterBySearch(items, "CITY")).toHaveLength(1);
    expect(filterBySearch(items, "wallpapers")).toHaveLength(2);
    expect(filterBySearch(items, "  ")).toHaveLength(3);
    expect(filterBySearch(items, "não-existe")).toHaveLength(0);
  });

  it("extrai o nome do arquivo do caminho", () => {
    expect(basename("/home/u/Imagens/foto.jpg")).toBe("foto.jpg");
    expect(basename("C:\\fotos\\praia.webm")).toBe("praia.webm");
    expect(basename("")).toBe("");
  });
});
