import type { TokenUsage } from "@/lib/types";

export type BudgetStatus = "healthy" | "warning" | "exceeded";
export type RouteStrategy = "preferred" | "economy";

export interface CostConfig {
  monthlyBudgetUsd: number;
  currentSpendUsd: number;
  alertThresholdPercent: number;
  requestsPerDay: number;
  successRatePercent: number;
  internalCostPer1kTokensUsd: number;
  preferredExternalModel: string;
  preferredExternalInputCostPer1kUsd: number;
  preferredExternalOutputCostPer1kUsd: number;
  economicalExternalModel: string;
  economicalExternalInputCostPer1kUsd: number;
  economicalExternalOutputCostPer1kUsd: number;
  samplePromptTokens: number;
  sampleCompletionTokens: number;
}

export interface CostSnapshot {
  monthlyBudgetUsd: number;
  currentSpendUsd: number;
  projectedMonthlySpendUsd: number;
  remainingBudgetUsd: number;
  budgetUsedPercent: number;
  alertThresholdPercent: number;
  budgetStatus: BudgetStatus;
  costPerAnswerUsd: number;
  costPerSuccessfulTaskUsd: number;
  internalModelCostPerAnswerUsd: number;
  preferredExternalCostPerAnswerUsd: number;
  economicalExternalCostPerAnswerUsd: number;
  estimatedSavingsPerAnswerUsd: number;
  successRatePercent: number;
  routingPolicy: string;
  recommendedRoute: string;
  preferredExternalModel: string;
  economicalExternalModel: string;
  warnings: string[];
}

const DEFAULT_CONFIG: CostConfig = {
  monthlyBudgetUsd: 50,
  currentSpendUsd: 12.4,
  alertThresholdPercent: 80,
  requestsPerDay: 42,
  successRatePercent: 84,
  internalCostPer1kTokensUsd: 0.0006,
  preferredExternalModel: "gpt-5.2",
  preferredExternalInputCostPer1kUsd: 0.002,
  preferredExternalOutputCostPer1kUsd: 0.008,
  economicalExternalModel: "gpt-5.2-mini",
  economicalExternalInputCostPer1kUsd: 0.0005,
  economicalExternalOutputCostPer1kUsd: 0.002,
  samplePromptTokens: 950,
  sampleCompletionTokens: 260,
};

function toUsd(value: number) {
  return Math.max(0, Math.round(value * 100000) / 100000);
}

function readNumber(value: string | undefined, fallback: number, minimum = 0) {
  if (value == null || value === "") {
    return fallback;
  }

  const parsed = Number(value);
  if (!Number.isFinite(parsed) || parsed < minimum) {
    return fallback;
  }

  return parsed;
}

function getPricingForModel(model: string, config: CostConfig) {
  if (model === config.economicalExternalModel) {
    return {
      inputCostPer1kUsd: config.economicalExternalInputCostPer1kUsd,
      outputCostPer1kUsd: config.economicalExternalOutputCostPer1kUsd,
      strategy: "economy" as const,
    };
  }

  return {
    inputCostPer1kUsd: config.preferredExternalInputCostPer1kUsd,
    outputCostPer1kUsd: config.preferredExternalOutputCostPer1kUsd,
    strategy: "preferred" as const,
  };
}

export function buildCostConfigFromEnv(
  env: Record<string, string | undefined>,
  overrides: Partial<CostConfig> = {},
): CostConfig {
  return {
    monthlyBudgetUsd: readNumber(env.COST_MONTHLY_BUDGET_USD, DEFAULT_CONFIG.monthlyBudgetUsd),
    currentSpendUsd: readNumber(env.COST_CURRENT_SPEND_USD, DEFAULT_CONFIG.currentSpendUsd),
    alertThresholdPercent: readNumber(
      env.COST_ALERT_THRESHOLD_PERCENT,
      DEFAULT_CONFIG.alertThresholdPercent,
    ),
    requestsPerDay: readNumber(env.COST_REQUESTS_PER_DAY, DEFAULT_CONFIG.requestsPerDay),
    successRatePercent: readNumber(
      env.COST_SUCCESS_RATE_PERCENT,
      DEFAULT_CONFIG.successRatePercent,
    ),
    internalCostPer1kTokensUsd: readNumber(
      env.INTERNAL_MODEL_COST_PER_1K_TOKENS_USD,
      DEFAULT_CONFIG.internalCostPer1kTokensUsd,
    ),
    preferredExternalModel:
      env.OPENAI_FALLBACK_MODEL || DEFAULT_CONFIG.preferredExternalModel,
    preferredExternalInputCostPer1kUsd: readNumber(
      env.OPENAI_INPUT_COST_PER_1K_TOKENS_USD,
      DEFAULT_CONFIG.preferredExternalInputCostPer1kUsd,
    ),
    preferredExternalOutputCostPer1kUsd: readNumber(
      env.OPENAI_OUTPUT_COST_PER_1K_TOKENS_USD,
      DEFAULT_CONFIG.preferredExternalOutputCostPer1kUsd,
    ),
    economicalExternalModel:
      env.OPENAI_FALLBACK_LOW_COST_MODEL ||
      env.OPENAI_FALLBACK_MODEL ||
      DEFAULT_CONFIG.economicalExternalModel,
    economicalExternalInputCostPer1kUsd: readNumber(
      env.OPENAI_LOW_COST_INPUT_PER_1K_TOKENS_USD,
      DEFAULT_CONFIG.economicalExternalInputCostPer1kUsd,
    ),
    economicalExternalOutputCostPer1kUsd: readNumber(
      env.OPENAI_LOW_COST_OUTPUT_PER_1K_TOKENS_USD,
      DEFAULT_CONFIG.economicalExternalOutputCostPer1kUsd,
    ),
    samplePromptTokens: readNumber(
      env.COST_SAMPLE_PROMPT_TOKENS,
      DEFAULT_CONFIG.samplePromptTokens,
    ),
    sampleCompletionTokens: readNumber(
      env.COST_SAMPLE_COMPLETION_TOKENS,
      DEFAULT_CONFIG.sampleCompletionTokens,
    ),
    ...overrides,
  };
}

export function estimateInternalCost(
  usage: TokenUsage,
  config: CostConfig = DEFAULT_CONFIG,
) {
  return toUsd((usage.totalTokens / 1000) * config.internalCostPer1kTokensUsd);
}

export function estimateExternalCost(
  usage: TokenUsage,
  model: string,
  config: CostConfig = DEFAULT_CONFIG,
) {
  const pricing = getPricingForModel(model, config);
  return toUsd(
    (usage.promptTokens / 1000) * pricing.inputCostPer1kUsd +
      (usage.completionTokens / 1000) * pricing.outputCostPer1kUsd,
  );
}

export function getBudgetStatus(config: CostConfig = DEFAULT_CONFIG): BudgetStatus {
  const budgetUsedPercent =
    config.monthlyBudgetUsd > 0
      ? (config.currentSpendUsd / config.monthlyBudgetUsd) * 100
      : 0;

  if (budgetUsedPercent >= 100) {
    return "exceeded";
  }

  if (budgetUsedPercent >= config.alertThresholdPercent) {
    return "warning";
  }

  return "healthy";
}

export function selectOpenAiRoute(
  input: {
    question: string;
    retrievalCount: number;
  },
  config: CostConfig = DEFAULT_CONFIG,
) {
  const budgetStatus = getBudgetStatus(config);
  const isComplex =
    input.question.trim().length > 220 || input.retrievalCount >= 3;
  const shouldUseEconomy =
    budgetStatus === "exceeded" ||
    (!isComplex && budgetStatus !== "healthy") ||
    !isComplex;
  const strategy: RouteStrategy = shouldUseEconomy ? "economy" : "preferred";
  const model =
    strategy === "economy"
      ? config.economicalExternalModel
      : config.preferredExternalModel;

  return {
    budgetStatus,
    strategy,
    model,
    routingPolicy:
      "Keep cheaper prompts on the economical route and reserve the stronger external model for longer, denser, or multi-source questions.",
    recommendedRoute:
      strategy === "economy"
        ? "economical external model"
        : "preferred external model",
  };
}

export function buildCostSnapshot(config: CostConfig = DEFAULT_CONFIG): CostSnapshot {
  const sampleUsage: TokenUsage = {
    promptTokens: config.samplePromptTokens,
    completionTokens: config.sampleCompletionTokens,
    totalTokens: config.samplePromptTokens + config.sampleCompletionTokens,
  };
  const preferredExternalCostPerAnswerUsd = estimateExternalCost(
    sampleUsage,
    config.preferredExternalModel,
    config,
  );
  const economicalExternalCostPerAnswerUsd = estimateExternalCost(
    sampleUsage,
    config.economicalExternalModel,
    config,
  );
  const internalModelCostPerAnswerUsd = estimateInternalCost(sampleUsage, config);
  const budgetUsedPercent =
    config.monthlyBudgetUsd > 0
      ? Math.min(999, (config.currentSpendUsd / config.monthlyBudgetUsd) * 100)
      : 0;
  const budgetStatus = getBudgetStatus(config);
  const routeSelection = selectOpenAiRoute(
    {
      question: "What changed across the uploaded sources and which chunk should I trust?",
      retrievalCount: 3,
    },
    config,
  );
  const costPerAnswerUsd =
    budgetStatus === "exceeded"
      ? economicalExternalCostPerAnswerUsd
      : preferredExternalCostPerAnswerUsd;
  const successRate = Math.max(1, config.successRatePercent) / 100;
  const costPerSuccessfulTaskUsd = toUsd(costPerAnswerUsd / successRate);
  const projectedMonthlySpendUsd = toUsd(costPerAnswerUsd * config.requestsPerDay * 30);
  const remainingBudgetUsd = toUsd(
    Math.max(0, config.monthlyBudgetUsd - config.currentSpendUsd),
  );
  const warnings: string[] = [];

  if (budgetStatus === "warning") {
    warnings.push(
      `Budget usage is above ${config.alertThresholdPercent}% so routing should bias toward the cheaper model by default.`,
    );
  }

  if (budgetStatus === "exceeded") {
    warnings.push(
      "Budget is over the configured monthly ceiling, so external answers should stay on the economical route until spending is reduced.",
    );
  }

  if (projectedMonthlySpendUsd > config.monthlyBudgetUsd) {
    warnings.push(
      "Projected monthly spend is higher than the current budget. Tighten routing or reduce expensive generations.",
    );
  }

  return {
    monthlyBudgetUsd: config.monthlyBudgetUsd,
    currentSpendUsd: config.currentSpendUsd,
    projectedMonthlySpendUsd,
    remainingBudgetUsd,
    budgetUsedPercent: toUsd(budgetUsedPercent),
    alertThresholdPercent: config.alertThresholdPercent,
    budgetStatus,
    costPerAnswerUsd,
    costPerSuccessfulTaskUsd,
    internalModelCostPerAnswerUsd,
    preferredExternalCostPerAnswerUsd,
    economicalExternalCostPerAnswerUsd,
    estimatedSavingsPerAnswerUsd: toUsd(
      preferredExternalCostPerAnswerUsd - internalModelCostPerAnswerUsd,
    ),
    successRatePercent: config.successRatePercent,
    routingPolicy: routeSelection.routingPolicy,
    recommendedRoute: routeSelection.recommendedRoute,
    preferredExternalModel: config.preferredExternalModel,
    economicalExternalModel: config.economicalExternalModel,
    warnings,
  };
}
