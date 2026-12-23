#!/usr/bin/env node
/**
 * 诗境 · Poetry Cinema — 12 模块流水线只读盘点与校验脚本
 * 严格约束：仅只读检查工作区文件，绝不修改 flow/、AGENTS.md 或 episodes/ 下任何既有文件。
 * 用法：
 *   node pipeline/validate.mjs
 *   node pipeline/validate.mjs --json
 *   node pipeline/validate.mjs --sync-graph   (仅刷新 pipeline/pipeline-graph.json 内的文件指纹)
 */
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const GRAPH_PATH = path.join(__dirname, "pipeline-graph.json");

const args = new Set(process.argv.slice(2));
const JSON_OUT = args.has("--json");
const SYNC_GRAPH = args.has("--sync-graph");

function sha256File(absPath) {
  const buf = fs.readFileSync(absPath);
  return {
    bytes: buf.length,
    sha256: crypto.createHash("sha256").update(buf).digest("hex"),
  };
}

function main() {
  if (!fs.existsSync(GRAPH_PATH)) {
    console.error("ERROR: pipeline-graph.json not found at", GRAPH_PATH);
    process.exit(1);
  }
  const graph = JSON.parse(fs.readFileSync(GRAPH_PATH, "utf8"));
  const errors = [];
  const warnings = [];

  // 1. Schema integrity checks
  const expectedLayers = ["D", "A", "B", "S", "C"];
  const layerIds = (graph.layers || []).map((l) => l.id);
  for (const id of expectedLayers) {
    if (!layerIds.includes(id)) errors.push(`Missing layer: ${id}`);
  }
  if ((graph.modules || []).length !== 12) {
    errors.push(`Expected 12 modules, got ${(graph.modules || []).length}`);
  }
  if ((graph.steps || []).length !== 14) {
    errors.push(`Expected 14 steps, got ${(graph.steps || []).length}`);
  }
  const expectedGates = ["G0", "G1", "G2", "G3", "G4", "G5", "G6"];
  const gateIds = (graph.gates || []).map((g) => g.id);
  for (const g of expectedGates) {
    if (!gateIds.includes(g)) errors.push(`Missing gate: ${g}`);
  }
  if ((graph.coreMechanisms || []).length !== 3) {
    errors.push(`Expected 3 coreMechanisms, got ${(graph.coreMechanisms || []).length}`);
  }
  if (!graph.dispatchModes?.modes?.human_gated || !graph.dispatchModes?.modes?.autonomous) {
    errors.push("Missing dual dispatch modes (human_gated / autonomous)");
  }
  const decIds = (graph.architectureDecisions || []).map((d) => d.id);
  for (const dec of ["DEC-010", "DEC-012"]) {
    if (!decIds.includes(dec)) errors.push(`Missing v5 architecture decision: ${dec}`);
  }
  if (!graph.corpusScale?.repository || (graph.corpusScale?.m01DurationRouting || []).length < 3) {
    errors.push("Missing corpusScale or M01 3-tier duration routing");
  }

  // 2. Verify all edge references
  const modSet = new Set((graph.modules || []).map((m) => m.id));
  for (const edge of graph.edges || []) {
    if (!modSet.has(edge.from) || !modSet.has(edge.to)) {
      errors.push(`Edge ${edge.id} references unknown module: ${edge.from} -> ${edge.to}`);
    }
  }

  // 3. Live read-only disk verification & SHA-256 comparison
  const moduleReports = [];
  let hashDriftCount = 0;

  for (const mod of graph.modules || []) {
    const artResults = [];
    for (const art of mod.episodeAudit?.artifacts || []) {
      const abs = path.join(ROOT, art.path);
      if (!fs.existsSync(abs)) {
        artResults.push({ path: art.path, kind: art.kind, exists: false, hashMatch: false });
        if (art.exists) {
          hashDriftCount++;
          warnings.push(`[${mod.id}] Recorded file missing on disk: ${art.path}`);
        }
        continue;
      }
      const live = sha256File(abs);
      const hashMatch = art.sha256 === live.sha256 && art.bytes === live.bytes;
      if (!hashMatch) {
        hashDriftCount++;
        warnings.push(`[${mod.id}] Hash drift on ${art.path}`);
        if (SYNC_GRAPH) {
          art.bytes = live.bytes;
          art.sha256 = live.sha256;
          art.exists = true;
        }
      }
      // Extra JSON structural sanity check
      let jsonValid = null;
      if (art.path.endsWith(".json")) {
        try {
          JSON.parse(fs.readFileSync(abs, "utf8"));
          jsonValid = true;
        } catch {
          jsonValid = false;
          errors.push(`[${mod.id}] Invalid JSON: ${art.path}`);
        }
      }
      artResults.push({
        path: art.path,
        kind: art.kind,
        exists: true,
        bytes: live.bytes,
        sha256Prefix: live.sha256.slice(0, 12),
        hashMatch,
        jsonValid,
      });
    }
    moduleReports.push({
      id: mod.id,
      layer: mod.layer,
      name: mod.name,
      owner: mod.ownerAgent?.name,
      status: mod.episodeAudit?.status,
      formal4minReady: mod.episodeAudit?.formal4minReady,
      artifactCount: artResults.length,
      artifacts: artResults,
      blockers: mod.episodeAudit?.blockers || [],
    });
  }

  // 4. Gate summary
  const gateReports = (graph.gates || []).map((g) => {
    const missingRequired = (g.requiredArtifacts || []).filter(
      (rel) => !fs.existsSync(path.join(ROOT, rel))
    );
    return {
      id: g.id,
      name: g.name,
      status: g.status,
      approvedBy: g.approvedBy,
      missingRequiredCount: missingRequired.length,
      missingRequired,
    };
  });

  if (SYNC_GRAPH && hashDriftCount > 0) {
    graph.generatedAt = new Date().toISOString();
    fs.writeFileSync(GRAPH_PATH, JSON.stringify(graph, null, 2) + "\n", "utf8");
  }

  const report = {
    ok: errors.length === 0,
    episode: graph.activeEpisode,
    activeMode: graph.dispatchModes?.activeMode,
    schemaCounts: {
      layers: graph.layers.length,
      modules: graph.modules.length,
      steps: graph.steps.length,
      gates: graph.gates.length,
      edges: graph.edges.length,
      coreMechanisms: graph.coreMechanisms.length,
      viewpoints: (graph.viewpoints || []).length,
    },
    hashDriftCount,
    errors,
    warnings,
    gates: gateReports,
    modules: moduleReports,
  };

  if (JSON_OUT) {
    console.log(JSON.stringify(report, null, 2));
  } else {
    console.log(`=== 诗境 12 模块流水线只读盘点校验（${graph.pipelineVersion || "v1"}） ===`);
    console.log(`剧集: ${report.episode.code} 《${report.episode.title}》 | 模式: ${report.activeMode}`);
    console.log(
      `架构规模: ${report.schemaCounts.layers} 层 / ${report.schemaCounts.modules} 模块 / ${report.schemaCounts.steps} 步 / ${report.schemaCounts.gates} 闸门 / ${report.schemaCounts.edges} 连线 / ${report.schemaCounts.coreMechanisms} 核心机制`
    );
    console.log(`校验结果: ${report.ok ? "PASS" : "FAIL"} | 哈希漂移: ${hashDriftCount} | 错误: ${errors.length} | 警告: ${warnings.length}`);
    console.log(`\n--- G0–G6 闸门状态 ---`);
    for (const g of gateReports) {
      const miss = g.missingRequiredCount > 0 ? ` (缺 ${g.missingRequiredCount} 项: ${g.missingRequired.join(", ")})` : " (必选产物齐全)";
      console.log(`  ${g.id} [${g.status.padEnd(11)}] ${g.name}${miss}`);
    }
    console.log(`\n--- M01–M12 模块盘点 ---`);
    for (const m of moduleReports) {
      console.log(`  ${m.id} (${m.layer}) [${String(m.status).padEnd(20)}] ${m.name} — ${m.owner} (实盘文件: ${m.artifactCount})`);
    }
    if (errors.length) {
      console.log("\nERRORS:", errors);
    }
    if (warnings.length) {
      console.log("\nWARNINGS:", warnings);
    }
  }

  process.exit(errors.length === 0 ? 0 : 1);
}

main();
