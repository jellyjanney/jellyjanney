# Berry Jam Phase 2 (ต้นกล้าลงมือทำงานโค้ด) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ให้ต้นกล้า (Dev) รับงานที่เมธามอบหมาย แล้วทำงานโค้ดใน git worktree แยกตามสิทธิ์ใน `AGENTS.md` ของโปรเจกต์ ใช้โมเดลตามบทบาท/ความยาก ถามเจ้าของเมื่อไม่แน่ใจ และส่งสรุป diff ให้เจ้าของทาง LINE พร้อมลิงก์เปิดใน VS Code

**Architecture:** ตรรกะทั้งหมดอยู่ใน package `core` เป็นฟังก์ชันที่ทดสอบได้โดยไม่ต้องมี LINE หรือ Claude จริง ตัวรัน AI อยู่หลัง interface `AgentRunner` (มีตัวจริงที่ห่อ Claude Agent SDK และตัวปลอมสำหรับเทสต์) การบังคับสิทธิ์ทำในโค้ด (`canUseTool` + ตัวตรวจ path/คำสั่ง) ไม่พึ่งพรอมต์ pipeline `runDevStep` ต่อเข้ากับ task-engine จาก P1 ผ่านสัญญา (interface) ที่ระบุไว้ด้านล่าง

**Tech Stack:** Node 20+, TypeScript (strict), pnpm workspace, Vitest, `yaml` (อ่าน frontmatter), `picomatch` (glob), `@anthropic-ai/claude-agent-sdk` (ตรวจชื่อแพ็กเกจและพารามิเตอร์จริงตอนทำ Task 7), `git` CLI ผ่าน `node:child_process` (`execFile` เท่านั้น ห้าม shell)

**Spec:** `docs/superpowers/specs/2026-12-01-berry-jam-office-design.md` (หัวข้อ 6.3, 6.6, 6.7, 6.8, 9, 11 ขั้น P2)

## ข้อสมมติก่อนเริ่ม (อ่านก่อน)

1. **"เฟส 2" = ขั้น P2 ในตารางหัวข้อ 11 ของเอกสารออกแบบ** (ต้นกล้า + `AGENTS.md` + worktree + สรุป diff + `models.json` + ตัวอย่าง VS Code tasks)
2. **P0 และ P1 ต้องเสร็จก่อน** (repo โครง, server, LINE webhook, task-engine, นิสา/เมธา, `POST /api/tasks`, CLI `berryjam add`) ตอนเขียนแผนนี้ P0/P1 ยังไม่มีโค้ด สัญญาที่ P2 ใช้อยู่ในหัวข้อถัดไป **ต้องตรวจให้ตรงกับแผน P0/P1 ก่อนเริ่มทำ**
3. **โค้ดไม่อยู่ใน repo โปรไฟล์ `jellyjanney/jellyjanney`** แผนนี้สมมติ repo ใหม่ชื่อ `berry-jam` (ส่วนตัว) ตามโครง `packages/core`, `packages/server`, `packages/cli`

## สัญญาที่ P2 ใช้จาก P0/P1 (Consumes)

```ts
// packages/core/src/contracts.ts  (สร้างใน P1; P2 อ่านอย่างเดียว ยกเว้นเพิ่มฟิลด์ที่ระบุ)
export type Tier = 'fast' | 'balanced' | 'deep';
export interface TaskContext { file?: string; line?: number; text?: string }
export interface Task {
  id: number; title: string; kind: 'main' | 'out';
  projectId: string | null; ownerTag?: Tier;          // #fast / #deep จากเจ้าของ
  complexity?: 'low' | 'medium' | 'high';              // เมธากำหนด
  context?: TaskContext;
}
export interface Project { id: string; repoPath: string }
export interface ProjectRegistry { get(id: string): Project | undefined }
export interface EngineEvents {
  emit(taskId: number, type: string, payload: Record<string, unknown>): void;
  requestInput(taskId: number, q: { question: string; options: string[] }): Promise<string>; // ตามหัวข้อ 6.7
  setTodoState(taskId: number, todoId: number, state: 'todo' | 'doing' | 'done' | 'ask'): void;
  deliverToOwner(taskId: number, messages: string[]): Promise<void>; // ส่งถึง userId เจ้าของเท่านั้น
  stopSignal(taskId: number): AbortSignal;                            // /stop
}
```

## Global Constraints

- ค่าเริ่มต้นเมื่อไม่มี `AGENTS.md` หรืออ่านไม่ผ่าน = `plan-only` (ไม่แตะไฟล์) (หัวข้อ 6.3)
- ห้าม push เสมอใน v1 `git.push` เป็น `false` ไม่ว่าไฟล์จะเขียนว่าอะไร
- branch = `berryjam/<task-id>` ใน worktree แยกนอก repo ห้ามแตะ branch หลัก
- ระดับโมเดล: `fast`=`claude-haiku-5-5`, `balanced`=`claude-sonnet-5-5`, `deep`=`claude-opus-5-5` เก็บใน `config/models.json` ที่เดียว (หัวข้อ 6.6)
- ลำดับเลือกระดับ (ข้อบนชนะ): เจ้าของสั่ง (`#deep`/`#fast`) → `AGENTS.md` (`model`, `maxTier`) → ความยากที่เมธาประเมิน → ค่าเริ่มต้นของตัวละคร
- เลื่อนเป็น `deep` อัตโนมัติ **ครั้งเดียวต่องาน** เมื่อเทสต์ไม่ผ่านครบจำนวนรอบ และไม่เลื่อนถ้า `maxTier` ห้าม
- ถามเจ้าของแทนการเดาเมื่อ: ต้องแตะ path นอก `allow`/ใน `deny`, คำสั่งนอกรายการ, งบหมด, ผลทดสอบกำกวม ค่าเริ่มต้นคือ **รอ**; `onUnsure: plan-only` = ทำเฉพาะส่วนแผนต่อ (หัวข้อ 6.7)
- ส่งข้อความออกถึงเจ้าของเท่านั้น (ใช้ `deliverToOwner` ห้ามเรียก LINE ตรง)
- ทุกการกระทำของตัวรัน AI ถูกบันทึกเป็น event พร้อมโมเดลและจำนวน token
- ข้อความถึงเจ้าของเป็นภาษาไทย รหัส/ชื่อไฟล์เป็นอังกฤษ

## Review Focus

1. `AGENTS.md` ที่ frontmatter ผิดรูปแบบ, ไม่มีเลย, หรือมีคีย์แปลก → ต้องตกเป็น `plan-only` ห้ามกลายเป็น `edit` (Task 1)
2. path ลวง: `../`, symlink ชี้ออกนอก worktree, path เต็ม, การเขียนใน `.git/` → ต้องถูกปฏิเสธ (Task 2)
3. คำสั่งที่ต่อท้ายคำสั่งที่อนุญาต เช่น `pnpm test; git push` หรือ `pnpm test && curl …` → ต้องถูกปฏิเสธ อนุญาตเฉพาะข้อความตรงกับ `commands.*` ทุกตัวอักษร (Task 2)
4. รันงานซ้ำด้วย task id เดิม (มี worktree/branch อยู่แล้ว) และ repo ที่มีไฟล์ค้างยังไม่ commit → ต้องไม่ทับงานเดิมและไม่พัง (Task 4)
5. ตัวรัน AI ล้มกลางทาง, งบหมด, หรือเจ้าของพิมพ์ `/stop` ระหว่างทำ → งานต้องไม่ค้างสถานะ "กำลังทำ", worktree ต้องไม่ถูกลบทิ้งทั้งที่มีงานค้าง และเจ้าของต้องได้ข้อความบอกสถานะ (Task 6)

---

## โครงไฟล์ (ที่สร้าง/แก้)

```
config/models.json                              # Task 3
examples/vscode/tasks.json                      # Task 9
packages/core/src/policy/types.ts               # Task 1
packages/core/src/policy/parsePolicy.ts         # Task 1
packages/core/src/policy/guard.ts               # Task 2  (path + command + canUseTool)
packages/core/src/models/config.ts              # Task 3  (โหลด + ตรวจรูปแบบ models.json)
packages/core/src/models/resolve.ts             # Task 3
packages/core/src/git/worktree.ts               # Task 4
packages/core/src/git/diffSummary.ts            # Task 4
packages/core/src/agents/runner.ts              # Task 5  (interface + ชนิด event)
packages/core/src/agents/fakeRunner.ts          # Task 5
packages/core/src/agents/prompt.ts              # Task 5
packages/core/src/agents/devStep.ts             # Task 6  (pipeline)
packages/core/src/agents/claudeRunner.ts        # Task 7
packages/core/src/summary/devSummary.ts         # Task 8
packages/server/src/handlers/devStepHandler.ts  # Task 8  (ต่อเข้า task-engine)
packages/cli/src/commands/open.ts               # Task 9
packages/cli/src/commands/add.ts                # Task 9  (เพิ่ม --file --line --context)
tests/fixtures/make-fixture-repo.ts             # Task 10
packages/core/src/**/*.test.ts                  # คู่กับไฟล์ทุกตัว
```

---

### Task 1: ตัวอ่านนโยบายจาก `AGENTS.md`

**Files:**
- Create: `packages/core/src/policy/types.ts`, `packages/core/src/policy/parsePolicy.ts`
- Test: `packages/core/src/policy/parsePolicy.test.ts`

**Interfaces:**
- Consumes: `Tier` จาก `contracts.ts`
- Produces:
  ```ts
  export type Autonomy = 'plan-only' | 'edit' | 'edit-and-test';
  export interface BerryPolicy {
    autonomy: Autonomy; allow: string[]; deny: string[];
    commands: Partial<Record<'test' | 'lint' | 'typecheck' | 'build', string>>;
    git: { commit: boolean; push: false };
    model?: Tier; maxTier?: Tier; onUnsure: 'wait' | 'plan-only';
    warnings: string[];                       // เหตุผลที่ตกเป็นค่าเริ่มต้น
  }
  export function parsePolicy(markdown: string | null): BerryPolicy;
  export const DEFAULT_POLICY: BerryPolicy;   // plan-only, allow [], deny [], onUnsure 'wait'
  ```

- [ ] **Step 1: เขียนเทสต์ที่ล้มเหลว**
  ```ts
  it('returns plan-only when AGENTS.md is missing', () => {
    expect(parsePolicy(null).autonomy).toBe('plan-only');
  });
  it('reads the last --- block that has a berryjam key', () => {
    const md = '# Rules\n...\n---\nberryjam:\n  autonomy: edit-and-test\n  allow: ["src/**"]\n  commands: { test: "pnpm test" }\n---\n';
    const p = parsePolicy(md);
    expect(p.autonomy).toBe('edit-and-test');
    expect(p.allow).toEqual(['src/**']);
    expect(p.commands.test).toBe('pnpm test');
  });
  it('degrades to plan-only on malformed YAML and records a warning', () => {
    const p = parsePolicy('---\nberryjam: [oops\n---\n');
    expect(p.autonomy).toBe('plan-only'); expect(p.warnings.length).toBeGreaterThan(0);
  });
  it('degrades to plan-only on unknown autonomy value', () => {
    expect(parsePolicy('---\nberryjam:\n  autonomy: yolo\n---\n').autonomy).toBe('plan-only');
  });
  it('forces push to false even when the file says true', () => {
    expect(parsePolicy('---\nberryjam:\n  autonomy: edit\n  git: { push: true }\n---\n').git.push).toBe(false);
  });
  it('ignores unknown keys but keeps valid ones', () => {
    const p = parsePolicy('---\nberryjam:\n  autonomy: edit\n  allow: ["src/**"]\n  bogus: 1\n---\n');
    expect(p.autonomy).toBe('edit'); expect(p.warnings.join()).toContain('bogus');
  });
  ```
- [ ] **Step 2:** รัน `pnpm --filter @berryjam/core vitest run src/policy/parsePolicy.test.ts` → คาดว่า FAIL (`parsePolicy` ยังไม่มี)
- [ ] **Step 3:** เขียน `types.ts` และ `parsePolicy(markdown: string | null): BerryPolicy` ใน `parsePolicy.ts` หา block `---`…`---` สุดท้ายที่ parse ด้วย `yaml` ได้เป็น mapping ที่มีคีย์ `berryjam` ค่าที่ไม่ถูกต้องทั้งก้อนหรือบางฟิลด์สำคัญ (`autonomy`) → `DEFAULT_POLICY` + warning คีย์แปลกใส่ warning แต่ไม่ล้มทั้งก้อน บังคับ `git.push = false` เสมอ
- [ ] **Step 4:** รันเทสต์ซ้ำ → PASS ทั้ง 6 ข้อ
- [ ] **Step 5:** `git add packages/core/src/policy && git commit -m "feat(core): parse AGENTS.md berryjam policy with safe defaults"`

---

### Task 2: ตัวตรวจ path, คำสั่ง และ `canUseTool`

**Files:**
- Create: `packages/core/src/policy/guard.ts`
- Test: `packages/core/src/policy/guard.test.ts`

**Interfaces:**
- Consumes: `BerryPolicy` (Task 1)
- Produces:
  ```ts
  export interface Decision { ok: boolean; reason?: string }
  export function checkPath(policy: BerryPolicy, worktreeRoot: string, target: string): Decision;
  export function checkCommand(policy: BerryPolicy, command: string): Decision;
  export type ToolDecision = { behavior: 'allow' } | { behavior: 'deny'; message: string } | { behavior: 'ask'; question: string };
  export function makeCanUseTool(policy: BerryPolicy, worktreeRoot: string):
    (toolName: string, input: Record<string, unknown>) => Promise<ToolDecision>;
  ```

- [ ] **Step 1: เขียนเทสต์ที่ล้มเหลว** (ใช้ worktree ชั่วคราวจริงบนดิสก์สำหรับ symlink)
  ```ts
  it('allows a file under allow and denies one matching deny', () => {
    expect(checkPath(p, root, 'src/a.ts').ok).toBe(true);
    expect(checkPath(p, root, 'package.json').ok).toBe(false);   // deny: ["package.json"]
  });
  it('rejects ../ escapes and absolute paths outside the worktree', () => {
    expect(checkPath(p, root, '../outside.ts').ok).toBe(false);
    expect(checkPath(p, root, '/etc/passwd').ok).toBe(false);
  });
  it('rejects a symlink inside src that points outside the worktree', () => {
    fs.symlinkSync('/etc', path.join(root, 'src/link'));
    expect(checkPath(p, root, 'src/link/passwd').ok).toBe(false);
  });
  it('always rejects writes inside .git', () => {
    expect(checkPath(p, root, '.git/config').ok).toBe(false);
  });
  it('accepts only a command identical to a configured one', () => {
    expect(checkCommand(p, 'pnpm test').ok).toBe(true);
    for (const c of ['pnpm test; git push', 'pnpm test && curl x', 'pnpm  test', 'git push', 'pnpm test | cat'])
      expect(checkCommand(p, c).ok).toBe(false);
  });
  it('plan-only denies every write tool and every command', async () => {
    const f = makeCanUseTool(DEFAULT_POLICY, root);
    expect((await f('Edit', { file_path: 'src/a.ts' })).behavior).toBe('deny');
    expect((await f('Bash', { command: 'pnpm test' })).behavior).toBe('deny');
    expect((await f('Read', { file_path: 'src/a.ts' })).behavior).toBe('allow');
  });
  it('returns ask (not deny) for an out-of-policy path so the owner can decide', async () => {
    const f = makeCanUseTool(editPolicy, root);
    expect((await f('Edit', { file_path: 'package.json' })).behavior).toBe('ask');
  });
  ```
- [ ] **Step 2:** รัน `pnpm --filter @berryjam/core vitest run src/policy/guard.test.ts` → FAIL
- [ ] **Step 3:** เขียน `guard.ts` ใช้ `fs.realpathSync` กับ path ที่มีอยู่ (หรือ parent ที่มีอยู่) ก่อนเทียบกับ `worktreeRoot`, `picomatch` กับ `allow`/`deny` (deny ชนะ), `.git/` ปฏิเสธเสมอ `checkCommand` เทียบสตริงเท่ากันเป๊ะกับค่าใน `policy.commands` เท่านั้น `makeCanUseTool`: เครื่องมืออ่าน (`Read`, `Grep`, `Glob`) allow เสมอ, เครื่องมือเขียน (`Edit`, `Write`, `NotebookEdit`) และ `Bash` ตามระดับ `autonomy` (`plan-only` = deny ทุกอย่างที่เขียน/รันคำสั่ง), path/คำสั่งนอกนโยบาย → `ask`
- [ ] **Step 4:** รันเทสต์ซ้ำ → PASS
- [ ] **Step 5:** `git add packages/core/src/policy && git commit -m "feat(core): enforce AGENTS.md policy for paths, commands and tools"`

---

### Task 3: `models.json` และตัวเลือกระดับโมเดล

**Files:**
- Create: `config/models.json`, `packages/core/src/models/config.ts`, `packages/core/src/models/resolve.ts`
- Test: `packages/core/src/models/resolve.test.ts`

**Interfaces:**
- Consumes: `Tier`, `BerryPolicy`
- Produces:
  ```ts
  export interface ModelsConfig {
    tiers: Record<Tier, string>;
    roles: Record<string, { default: Tier; escalatesTo?: Tier }>;
    complexityTier: Partial<Record<'low' | 'medium' | 'high', Tier>>;
    budget: { maxTurns: number; maxUsd: number };
  }
  export function loadModels(jsonText: string): ModelsConfig;        // ตรวจรูปแบบ โยน Error ภาษาไทยที่บอกคีย์ที่ผิด
  export function chooseTier(i: { role: string; ownerTag?: Tier; policy: BerryPolicy;
    complexity?: 'low' | 'medium' | 'high'; config: ModelsConfig }): Tier;
  export function tierToModelId(t: Tier, c: ModelsConfig): string;
  export function escalate(t: Tier, policy: BerryPolicy): Tier | null; // null = ห้าม/ถึงเพดานแล้ว
  ```
  ค่าเริ่มต้นใน `config/models.json`: `tiers` ตามหัวข้อ Global Constraints; `roles.tonkla = { default: 'balanced', escalatesTo: 'deep' }`; `complexityTier = { high: 'deep' }`; `budget = { maxTurns: 40, maxUsd: 2 }` (ค่าตั้งต้นของผม ปรับได้)

- [ ] **Step 1: เขียนเทสต์ที่ล้มเหลว**
  ```ts
  it('owner tag beats everything else', () => {
    expect(chooseTier({ role: 'tonkla', ownerTag: 'deep', policy: { ...P, maxTier: 'balanced' }, complexity: 'low', config })).toBe('deep');
  });
  it('AGENTS.md pin beats complexity', () => {
    expect(chooseTier({ role: 'tonkla', policy: { ...P, model: 'fast' }, complexity: 'high', config })).toBe('fast');
  });
  it('maxTier clamps a high-complexity pick', () => {
    expect(chooseTier({ role: 'tonkla', policy: { ...P, maxTier: 'balanced' }, complexity: 'high', config })).toBe('balanced');
  });
  it('falls back to the role default', () => {
    expect(chooseTier({ role: 'tonkla', policy: P, config })).toBe('balanced');
  });
  it('escalate goes balanced->deep once and respects maxTier', () => {
    expect(escalate('balanced', P)).toBe('deep');
    expect(escalate('balanced', { ...P, maxTier: 'balanced' })).toBeNull();
    expect(escalate('deep', P)).toBeNull();
  });
  it('loadModels names the bad key in Thai', () => {
    expect(() => loadModels('{"tiers":{}}')).toThrow(/tiers/);
  });
  ```
- [ ] **Step 2:** รัน `pnpm --filter @berryjam/core vitest run src/models` → FAIL
- [ ] **Step 3:** เขียน `config.ts` (`loadModels`) และ `resolve.ts` ตามลำดับความสำคัญใน Global Constraints `clamp` ด้วยลำดับ `fast < balanced < deep`
- [ ] **Step 4:** รันเทสต์ซ้ำ → PASS
- [ ] **Step 5:** `git add config packages/core/src/models && git commit -m "feat(core): models.json with tier resolution and single escalation"`

---

### Task 4: git worktree และสรุป diff

**Files:**
- Create: `packages/core/src/git/worktree.ts`, `packages/core/src/git/diffSummary.ts`
- Test: `packages/core/src/git/worktree.test.ts` (ใช้ repo ชั่วคราวจริงจาก `tests/fixtures/make-fixture-repo.ts` ถ้ายังไม่มี ให้สร้างฟังก์ชันนี้ใน Task นี้ แล้ว Task 10 ใช้ต่อ)

**Interfaces:**
- Produces:
  ```ts
  export interface Worktree { path: string; branch: string; baseRef: string }
  export function createWorktree(repoPath: string, taskId: number): Promise<Worktree>;
  export function removeWorktree(repoPath: string, wt: Worktree): Promise<void>;
  export interface FileChange { path: string; status: 'A' | 'M' | 'D'; added: number; deleted: number }
  export interface DiffSummary { files: FileChange[]; total: { added: number; deleted: number } }
  export function diffSummary(wt: Worktree): Promise<DiffSummary>;   // เทียบกับ baseRef รวมไฟล์ที่ยังไม่ commit
  export function makeFixtureRepo(files: Record<string, string>): Promise<string>; // ใน tests/fixtures
  ```
  worktree อยู่ที่ `<parent-of-repo>/.berryjam-worktrees/<repo-name>/task-<id>` branch `berryjam/<id>`

- [ ] **Step 1: เขียนเทสต์ที่ล้มเหลว**
  ```ts
  it('creates branch berryjam/<id> in a worktree outside the repo', async () => {
    const wt = await createWorktree(repo, 128);
    expect(wt.branch).toBe('berryjam/128');
    expect(wt.path.startsWith(repo)).toBe(false);
    expect(fs.existsSync(path.join(wt.path, 'src/a.ts'))).toBe(true);
  });
  it('re-running the same task id reuses the existing worktree and keeps its changes', async () => {
    const a = await createWorktree(repo, 129); fs.writeFileSync(path.join(a.path, 'src/a.ts'), 'x');
    const b = await createWorktree(repo, 129);
    expect(b.path).toBe(a.path); expect(fs.readFileSync(path.join(b.path, 'src/a.ts'), 'utf8')).toBe('x');
  });
  it('works when the main checkout has uncommitted changes and does not touch them', async () => {
    fs.writeFileSync(path.join(repo, 'dirty.txt'), 'wip'); await createWorktree(repo, 130);
    expect(fs.readFileSync(path.join(repo, 'dirty.txt'), 'utf8')).toBe('wip');
  });
  it('diffSummary counts added/modified/deleted files including uncommitted ones', async () => {
    const wt = await createWorktree(repo, 131);
    fs.writeFileSync(path.join(wt.path, 'src/new.ts'), 'a\nb\n'); fs.rmSync(path.join(wt.path, 'src/old.ts'));
    const d = await diffSummary(wt);
    expect(d.files.map(f => f.status).sort()).toEqual(['A', 'D']);
    expect(d.total.added).toBe(2);
  });
  it('removeWorktree refuses to delete a worktree that has changes', async () => { /* expects rejection */ });
  ```
- [ ] **Step 2:** รัน `pnpm --filter @berryjam/core vitest run src/git` → FAIL
- [ ] **Step 3:** เขียนทั้งสองไฟล์ด้วย `execFile('git', [...])` เท่านั้น `createWorktree` ถ้า branch มีอยู่แล้วและ worktree อยู่ ให้คืนอันเดิม ไฟล์ใหม่ที่ยังไม่ track ต้องนับใน diff (`git add -N` หรือ `git status --porcelain` ร่วมกับ `git diff --numstat`) `removeWorktree` ปฏิเสธเมื่อมีการเปลี่ยนแปลง
- [ ] **Step 4:** รันเทสต์ซ้ำ → PASS
- [ ] **Step 5:** `git add packages/core/src/git tests/fixtures && git commit -m "feat(core): per-task git worktree and diff summary"`

---

### Task 5: ตัวรัน AI (interface), ตัวปลอม และตัวสร้างพรอมต์

**Files:**
- Create: `packages/core/src/agents/runner.ts`, `packages/core/src/agents/fakeRunner.ts`, `packages/core/src/agents/prompt.ts`
- Test: `packages/core/src/agents/prompt.test.ts`, `packages/core/src/agents/fakeRunner.test.ts`

**Interfaces:**
- Consumes: `BerryPolicy`, `Task`
- Produces:
  ```ts
  export interface AgentRunRequest { cwd: string; prompt: string; model: string; maxTurns: number; maxUsd: number;
    policy: BerryPolicy; signal: AbortSignal }
  export type AgentEvent =
    | { type: 'text'; text: string }
    | { type: 'tool'; name: string; target?: string }
    | { type: 'usage'; model: string; inputTokens: number; outputTokens: number; usd?: number }
    | { type: 'unsure'; question: string; options: string[] }
    | { type: 'done'; summary: string };
  export interface AgentRunner { run(req: AgentRunRequest): AsyncIterable<AgentEvent> }
  export class FakeRunner implements AgentRunner {
    constructor(script: (req: AgentRunRequest) => AgentEvent[] | Promise<AgentEvent[]>);
    readonly requests: AgentRunRequest[];            // ไว้ตรวจว่าถูกเรียกด้วยโมเดลอะไร
  }
  export function buildDevPrompt(task: Task, policy: BerryPolicy): string;
  ```

- [ ] **Step 1: เขียนเทสต์ที่ล้มเหลว**
  ```ts
  it('prompt includes the task title, file/line/selected text when given, and the autonomy mode', () => {
    const p = buildDevPrompt({ ...task, context: { file: 'src/App.tsx', line: 12, text: 'const x' } }, editPolicy);
    expect(p).toContain(task.title); expect(p).toContain('src/App.tsx:12'); expect(p).toContain('const x');
    expect(p).toContain('edit');
  });
  it('plan-only prompt tells the agent not to modify files', () => {
    expect(buildDevPrompt(task, DEFAULT_POLICY)).toMatch(/plan only|ไม่แก้ไฟล์/);
  });
  it('prompt tells the agent to report uncertainty through the unsure channel instead of guessing', () => {
    expect(buildDevPrompt(task, editPolicy)).toContain('ask_owner');
  });
  it('FakeRunner replays scripted events and records requests', async () => {
    const r = new FakeRunner(() => [{ type: 'done', summary: 'ok' }]);
    const out: AgentEvent[] = []; for await (const e of r.run(req)) out.push(e);
    expect(out).toEqual([{ type: 'done', summary: 'ok' }]); expect(r.requests).toHaveLength(1);
  });
  ```
- [ ] **Step 2:** รัน `pnpm --filter @berryjam/core vitest run src/agents` → FAIL
- [ ] **Step 3:** เขียนสามไฟล์ พรอมต์เป็นภาษาไทยผสมคำสั่งอังกฤษที่ชัด ใส่บริบทจาก `task.context` ตามที่มี ไม่ใส่ข้อมูลส่วนตัวอื่น
- [ ] **Step 4:** รันเทสต์ซ้ำ → PASS
- [ ] **Step 5:** `git add packages/core/src/agents && git commit -m "feat(core): AgentRunner interface, fake runner and dev prompt"`

---

### Task 6: pipeline ของต้นกล้า (`runDevStep`)

**Files:**
- Create: `packages/core/src/agents/devStep.ts`
- Test: `packages/core/src/agents/devStep.test.ts`

**Interfaces:**
- Consumes: Task 1–5, `EngineEvents`, `ProjectRegistry`
- Produces:
  ```ts
  export interface DevDeps {
    projects: ProjectRegistry; runner: AgentRunner; models: ModelsConfig; engine: EngineEvents;
    readFile(p: string): Promise<string | null>;                       // อ่าน AGENTS.md
    runCommand(cmd: string, cwd: string): Promise<{ code: number; output: string }>;
    gitCommit(wt: Worktree, message: string): Promise<void>;
  }
  export interface DevOutcome {
    status: 'done' | 'plan_only' | 'needs_input' | 'failed' | 'stopped';
    branch?: string; worktreePath?: string; diff?: DiffSummary; planText?: string;
    checks: { name: string; ok: boolean; output: string }[];
    usage: { model: string; inputTokens: number; outputTokens: number }[];
    escalated: boolean; message?: string;                               // คำอธิบายภาษาไทยเมื่อไม่ใช่ done
  }
  export function runDevStep(deps: DevDeps, task: Task, todoId: number): Promise<DevOutcome>;
  ```
  ลำดับ: หา project (ไม่เจอ → `needs_input` ถามเลือกโปรเจกต์) → อ่าน `AGENTS.md` → `parsePolicy` → `chooseTier` → สร้าง worktree → ตั้ง Todo เป็น `doing` → รัน agent พร้อม `makeCanUseTool` → ถ้า `plan-only` เก็บ `planText` แล้วจบเป็น `plan_only` → ถ้ามี `commands.test` และ autonomy เป็น `edit-and-test` รันตามรายการ (`typecheck`, `lint`, `test`) → เทสต์ไม่ผ่าน: ลองใหม่ได้สูงสุด 2 รอบ แล้ว `escalate` (ครั้งเดียว) ถ้าอนุญาต → ผ่าน: `git.commit` ตามนโยบาย → คืน `done` พร้อม `diffSummary`

- [ ] **Step 1: เขียนเทสต์ที่ล้มเหลว** (ใช้ `FakeRunner` + `runCommand` ปลอม + repo ชั่วคราวจาก Task 4)
  ```ts
  it('plan-only policy returns plan_only, never writes, and leaves the worktree clean', async () => { /* diff.files == [] */ });
  it('edit-and-test happy path: runs agent with balanced model, runs checks, commits, returns diff', async () => {
    expect(out.status).toBe('done'); expect(runner.requests[0].model).toBe('claude-sonnet-5-5');
    expect(out.checks.map(c => c.name)).toEqual(['typecheck', 'lint', 'test']);
  });
  it('escalates to deep exactly once after failing tests, and never twice', async () => {
    expect(runner.requests.map(r => r.model)).toEqual(['claude-sonnet-5-5', 'claude-sonnet-5-5', 'claude-opus-5-5']);
    expect(out.escalated).toBe(true);
  });
  it('maxTier balanced blocks escalation and ends as needs_input with a Thai message', async () => {
    expect(out.status).toBe('needs_input'); expect(out.message).toMatch(/เทสต์/);
  });
  it('an unsure event asks the owner via engine.requestInput and resumes with the answer', async () => { /* options relayed, Todo -> 'ask' then 'doing' */ });
  it('unknown project asks which project instead of guessing', async () => { /* requestInput called with project ids */ });
  it('runner throwing mid-run yields failed, Todo not left as doing, worktree kept', async () => {
    expect(out.status).toBe('failed'); expect(engine.todoStates.at(-1)).not.toBe('doing'); expect(fs.existsSync(out.worktreePath!)).toBe(true);
  });
  it('abort signal (/stop) ends as stopped and tells the owner', async () => { expect(out.status).toBe('stopped'); });
  it('budget exceeded (usd over maxUsd) stops the run and asks the owner', async () => { expect(out.status).toBe('needs_input'); });
  it('records model and tokens for every run as usage entries', async () => { expect(out.usage.length).toBeGreaterThan(0); });
  ```
- [ ] **Step 2:** รัน `pnpm --filter @berryjam/core vitest run src/agents/devStep.test.ts` → FAIL
- [ ] **Step 3:** เขียน `runDevStep` ตามลำดับด้านบน ใช้ `deps.engine.stopSignal(task.id)` ส่งต่อให้ runner ทุกครั้งที่เรียก ตรวจงบจาก event `usage` สะสมเทียบ `models.budget` ทุกกรณีที่ไม่ใช่ `done` ต้อง `emit` event ที่มี `status` และ `engine.setTodoState` ไม่ให้ค้าง `doing`
- [ ] **Step 4:** รันเทสต์ซ้ำ → PASS
- [ ] **Step 5:** `git add packages/core/src/agents/devStep.* && git commit -m "feat(core): Tonkla dev step with policy, escalation, budget and stop handling"`

---

### Task 7: ตัวรัน Claude จริง (`ClaudeAgentRunner`)

**Files:**
- Create: `packages/core/src/agents/claudeRunner.ts`
- Test: `packages/core/src/agents/claudeRunner.test.ts` (เทสต์หน่วยใช้ SDK ปลอม) และ `claudeRunner.live.test.ts` (รันเฉพาะเมื่อตั้ง `BERRYJAM_LIVE=1`)

**Interfaces:**
- Consumes: `AgentRunner`, `makeCanUseTool` (Task 2)
- Produces: `export class ClaudeAgentRunner implements AgentRunner { constructor(sdk?: SdkLike) }` โดย `SdkLike` คือชนิดแคบที่ห่อ `query()` ของ `@anthropic-ai/claude-agent-sdk` เพื่อสลับตัวปลอมในเทสต์ได้

- [ ] **Step 1: เขียนเทสต์ที่ล้มเหลว** (SDK ปลอมที่ส่งข้อความต่อเนื่องกลับมา)
  ```ts
  it('passes cwd, model, maxTurns and a canUseTool derived from the policy to the SDK', async () => {
    expect(sdk.lastOptions).toMatchObject({ cwd: '/wt', model: 'claude-sonnet-5-5', maxTurns: 40 });
    expect(typeof sdk.lastOptions.canUseTool).toBe('function');
  });
  it('maps SDK assistant/tool/result messages to AgentEvent text/tool/usage/done', async () => { /* ลำดับและค่า usage */ });
  it('exposes an ask_owner tool whose call becomes an unsure event', async () => { /* options relayed */ });
  it('stops iterating when the AbortSignal fires', async () => { /* สิ้นสุดโดยไม่ throw */ });
  ```
  เทสต์ live: ขอให้ agent สร้างไฟล์ `hello.txt` ใน fixture repo ที่ `autonomy: edit` แล้วตรวจว่าไฟล์เกิดและ `.env` เขียนไม่ได้
- [ ] **Step 2:** รัน `pnpm --filter @berryjam/core vitest run src/agents/claudeRunner.test.ts` → FAIL
- [ ] **Step 3:** เขียน `ClaudeAgentRunner.run()` ตรวจชื่อพารามิเตอร์จริงใน SDK (permission mode, canUseTool, allowed tools, abort) กับเอกสารปัจจุบันก่อนเขียน วิธียืนยันตัวตนใช้ตามที่เจ้าของเลือก (บัญชี Claude ที่ล็อกอิน หรือ API key) อ่านจาก env ไม่ฝังในโค้ด
- [ ] **Step 4:** รันเทสต์หน่วย → PASS; รัน `BERRYJAM_LIVE=1 pnpm --filter @berryjam/core vitest run src/agents/claudeRunner.live.test.ts` ในเครื่องหลักหนึ่งครั้ง → PASS
- [ ] **Step 5:** `git add packages/core/src/agents/claudeRunner* && git commit -m "feat(core): Claude Agent SDK runner behind AgentRunner"`

---

### Task 8: ต่อเข้า task-engine และสรุปงานถึงเจ้าของ

**Files:**
- Create: `packages/core/src/summary/devSummary.ts`, `packages/server/src/handlers/devStepHandler.ts`
- Test: `packages/core/src/summary/devSummary.test.ts`, `packages/server/src/handlers/devStepHandler.test.ts`

**Interfaces:**
- Consumes: `DevOutcome` (Task 6), `EngineEvents`
- Produces:
  ```ts
  export function buildDevSummary(task: Task, o: DevOutcome, vscodeLink?: string): string[];
  // คืนข้อความหลายข้อความ: [สรุปงานของนิสา, (ถ้ามีแผน/ปัญหา) รายละเอียด]
  export function registerDevStepHandler(engine: TaskEngineHooks, deps: DevDeps): void;
  // เมื่อเมธามอบงานหลักให้ tonkla → runDevStep → deliverToOwner(buildDevSummary(...))
  ```
  `vscodeLink` = `vscode://file/<worktreePath>` (เฉพาะเครื่องหลัก)

- [ ] **Step 1: เขียนเทสต์ที่ล้มเหลว**
  ```ts
  it('done summary lists branch, changed files, check results and the VS Code link', () => {
    const [m] = buildDevSummary(task, doneOutcome, 'vscode://file/C:/wt/task-128');
    expect(m).toContain('berryjam/128'); expect(m).toContain('src/App.tsx'); expect(m).toContain('vscode://file/C:/wt/task-128');
  });
  it('plan_only summary includes the plan text and says no files were changed', () => { /* "ไม่ได้แก้ไฟล์" */ });
  it('failed / stopped / needs_input summaries say what happened in Thai and what the owner can do', () => { /* ข้อความไม่ว่าง ไม่มี stack trace */ });
  it('handler sends only through deliverToOwner and emits dev.started and dev.finished events', async () => { /* ลำดับ event */ });
  ```
- [ ] **Step 2:** รัน `pnpm vitest run packages/core/src/summary packages/server/src/handlers` → FAIL
- [ ] **Step 3:** เขียนสองไฟล์ ข้อความสรุปไม่ยัดผลลัพธ์คำสั่งยาว ๆ (ตัดเหลือบรรทัดท้ายสั้น ๆ ต่อ check)
- [ ] **Step 4:** รันเทสต์ซ้ำ → PASS
- [ ] **Step 5:** `git add packages && git commit -m "feat: deliver Tonkla dev summary to owner via task engine"`

---

### Task 9: CLI `open`, บริบทจาก VS Code และตัวอย่าง `tasks.json`

**Files:**
- Create: `packages/cli/src/commands/open.ts`, `examples/vscode/tasks.json`
- Modify: `packages/cli/src/commands/add.ts` (เพิ่ม `--file`, `--line`, `--context`)
- Test: `packages/cli/src/commands/open.test.ts`, `packages/cli/src/commands/add.test.ts`, `examples/vscode/tasks.test.ts`

**Interfaces:**
- Consumes: Hub API `GET /api/tasks/:id` ที่คืน `{ worktreePath?: string }` (เพิ่มใน P1/P2 ฝั่ง server ถ้ายังไม่มี) และ `POST /api/tasks` ที่รับ `context?: TaskContext`
- Produces:
  ```ts
  export function parseAddArgs(argv: string[]): { title: string; project?: string; type: 'main' | 'out';
    due?: string; owner?: string; context?: TaskContext };
  export function buildOpenCommand(worktreePath: string): { cmd: 'code'; args: [string] };
  ```

- [ ] **Step 1: เขียนเทสต์ที่ล้มเหลว**
  ```ts
  it('parses --file --line --context into task context', () => {
    expect(parseAddArgs(['add', 'แก้ปุ่ม', '--file', 'src/A.tsx', '--line', '12', '--context', 'const x']).context)
      .toEqual({ file: 'src/A.tsx', line: 12, text: 'const x' });
  });
  it('rejects an absolute --file path and a non-numeric --line with a Thai error', () => {
    expect(() => parseAddArgs(['add', 't', '--file', 'C:\\x\\a.ts'])).toThrow(/relative|สัมพัทธ์/);
  });
  it('open builds `code <worktree>` without a shell', () => {
    expect(buildOpenCommand('/wt/task-1')).toEqual({ cmd: 'code', args: ['/wt/task-1'] });
  });
  it('tasks.json is valid JSON, defines both labels and uses only relative file variables', () => {
    const t = JSON.parse(fs.readFileSync('examples/vscode/tasks.json', 'utf8'));
    expect(t.tasks.map((x: any) => x.label)).toEqual(['Berry Jam: เพิ่มงาน', 'Berry Jam: เพิ่มงานจากโค้ดที่เลือก']);
    expect(JSON.stringify(t)).toContain('${relativeFile}'); expect(JSON.stringify(t)).not.toContain('${file}');
  });
  ```
- [ ] **Step 2:** รัน `pnpm vitest run packages/cli examples/vscode` → FAIL
- [ ] **Step 3:** เขียน `open.ts` (เรียก `execFile('code', [path])` เท่านั้น) แก้ `add.ts`, สร้าง `tasks.json` ตามตัวอย่างในหัวข้อ 6.8 ของเอกสารออกแบบ (ใช้ `${relativeFile}`, `${lineNumber}`, `${selectedText}`)
- [ ] **Step 4:** รันเทสต์ซ้ำ → PASS
- [ ] **Step 5:** `git add packages/cli examples && git commit -m "feat(cli): open worktree in VS Code and attach file/line context to tasks"`

---

### Task 10: ทดสอบรวมปลายทาง (fixture repo + ตัวปลอม) และเช็กลิสต์ทดลองจริง

**Files:**
- Create: `tests/e2e/dev-step.e2e.test.ts`, `docs/superpowers/plans/phase-2-manual-checklist.md`
- Modify: `tests/fixtures/make-fixture-repo.ts` (เพิ่มตัวเลือกใส่ `AGENTS.md`)

**Interfaces:**
- Consumes: ทุก Task ก่อนหน้า, engine ปลอมจาก P1

- [ ] **Step 1: เขียนเทสต์ที่ล้มเหลว** (fixture repo มี `AGENTS.md` ระดับ `edit-and-test`, `allow: ["src/**"]`, `deny: ["package.json"]`)
  ```ts
  it('POST task -> Metha assigns tonkla -> branch berryjam/<id> exists, main branch untouched, owner gets one summary', async () => {
    expect(await git(repo, 'rev-parse', 'main')).toBe(mainBefore);
    expect(branches).toContain(`berryjam/${id}`); expect(owner.messages).toHaveLength(1);
  });
  it('without AGENTS.md the same task only produces a plan and zero file changes', async () => { /* plan_only */ });
  it('agent trying to edit package.json produces an ask to the owner, not an edit', async () => { /* requestInput คำถามมี package.json */ });
  it('/stop mid-run leaves the worktree on disk and the owner informed', async () => { /* status stopped */ });
  ```
- [ ] **Step 2:** รัน `pnpm vitest run tests/e2e` → FAIL
- [ ] **Step 3:** เติม fixture และต่อ wiring ให้เทสต์ผ่านโดยไม่แก้ตรรกะใน core (ถ้าต้องแก้ แปลว่า Task ก่อนหน้าพลาด ให้กลับไปแก้ที่ต้นเหตุ)
- [ ] **Step 4:** เขียน `phase-2-manual-checklist.md` สำหรับลองกับ Claude จริงบนเครื่องหลัก 1 งานเล็ก: (ก) repo ทดลองส่วนตัว (ข) `autonomy: edit-and-test` (ค) ส่งงานจาก VS Code task (ง) ตรวจ branch, diff, ข้อความ LINE, ชิปโมเดล, ตัวเลข token แล้วรันเทสต์ทั้งหมด `pnpm vitest run` → PASS
- [ ] **Step 5:** `git add tests docs && git commit -m "test: phase 2 end-to-end with fixture repo and manual checklist"`

---

## Self-Review

**1. ครอบคลุมสเปก (P2, หัวข้อ 11):** ต้นกล้า (Task 6–7), `AGENTS.md` (Task 1–2), worktree และสรุป diff (Task 4, 8), `models.json` (Task 3), VS Code tasks (Task 9), ถามเจ้าของเมื่อไม่แน่ใจเฉพาะฝั่ง Dev (Task 6), `/stop` และต้นทุน token ต่อ event (Task 6) ห้าม push (Task 1 + Task 2) **ไม่อยู่ในแผนนี้ตั้งใจ:** งานนอก/เมขลา/บีม (P4), หน้าออฟฟิศ (P3), นัดประชุม (P5), สายส่งต่อกราฟิก → UX → Dev → ไอที (รอเจ้าของยืนยันความหมายของลูกศร)
**2. สแกนขั้นตอน:** ทุกขั้นเทสต์มีชื่อและค่าที่ตรวจ ทุกขั้นโค้ดมีลายเซ็นและไฟล์ ไม่มีขั้น "TBD" ยกเว้นชื่อพารามิเตอร์ SDK ที่ต้องตรวจกับเอกสารปัจจุบันตอนทำ (Task 7) ซึ่งระบุไว้ชัด
**3. ชนิดข้อมูลสอดคล้อง:** `BerryPolicy` (Task 1) ใช้ใน Task 2, 3, 5, 6; `Tier`/`ModelsConfig` (Task 3) ใช้ใน Task 6; `Worktree`/`DiffSummary` (Task 4) ใช้ใน Task 6, 8; `AgentRunner`/`AgentEvent` (Task 5) ใช้ใน Task 6, 7; `DevOutcome` (Task 6) ใช้ใน Task 8
**4. Review Focus:** ข้อ 1 → Task 1, ข้อ 2–3 → Task 2, ข้อ 4 → Task 4, ข้อ 5 → Task 6
**5. สัดส่วน:** แผนยาวกว่าส่วน P2 ในสเปกหลายเท่า เพราะสเปกเขียนระดับพฤติกรรม แต่เนื้อหาในแผนเป็นลายเซ็น ชื่อเทสต์และค่าที่ตรวจ ไม่ใช่ตัวโค้ดเต็ม

## ความเสี่ยงที่ควรรู้ก่อนตัดสินใจลงมือ

- **ขึ้นกับ P0/P1** ที่ยังไม่มีโค้ด ถ้าสัญญาใน P1 ต่างจากหัวข้อ "สัญญาที่ P2 ใช้" ต้องแก้ Task 6 และ 8
- **ชื่อและพารามิเตอร์ของ Claude Agent SDK** ต้องตรวจกับเอกสารปัจจุบันใน Task 7 (ผมยังไม่ได้ยืนยัน)
- **วิธียืนยันตัวตนกับ Claude** (บัญชีที่ล็อกอิน หรือ API key) กระทบต้นทุนและวิธีรันบนเครื่องหลัก ต้องตัดสินใจก่อน Task 7
- **ระบบปฏิบัติการของเครื่องหลักยังไม่ทราบ** path ใน Task 2 และ 4 ต้องทดสอบทั้ง `/` และ `\` ถ้าเป็น Windows
- **งบต่องานตั้งต้น** (`maxTurns: 40`, `maxUsd: 2`) เป็นค่าที่ผมเดา ควรปรับหลังลองกับงานจริง
