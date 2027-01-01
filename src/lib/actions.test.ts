import { beforeEach, describe, expect, it } from "vitest";
import { acceptRefresh, beginRefresh, markMutationApplied, resetStateOrdering } from "./actions";

describe("ordem das respostas de estado", () => {
  beforeEach(() => resetStateOrdering());

  it("aceita leituras em ordem", () => {
    const first = beginRefresh();
    expect(acceptRefresh(first)).toBe(true);
    const second = beginRefresh();
    expect(acceptRefresh(second)).toBe(true);
  });

  it("descarta leitura antiga que chega depois de uma mais nova", () => {
    const old = beginRefresh();
    const recent = beginRefresh();
    expect(acceptRefresh(recent)).toBe(true);
    expect(acceptRefresh(old)).toBe(false);
  });

  it("uma ação concluída invalida leituras já em andamento", () => {
    const inflight = beginRefresh();
    markMutationApplied();
    expect(acceptRefresh(inflight)).toBe(false);
    expect(acceptRefresh(beginRefresh())).toBe(true);
  });
});
