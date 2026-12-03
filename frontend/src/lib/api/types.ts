import type { components } from "./schema";

export type ApiSchemas = components["schemas"];
export type Workspace = ApiSchemas["WorkspaceResponse"];
export type APIKey = ApiSchemas["APIKeyResponse"];
export type IssuedAPIKey = ApiSchemas["IssuedAPIKeyResponse"];
export type Lead = ApiSchemas["LeadSearchItem"];
export type LeadSearchResponse = ApiSchemas["LeadSearchResponse"];
export type LeadScore = ApiSchemas["LeadScoreResponse"];
export type RuleExplanation = ApiSchemas["RuleExplanation"];
export type ScoringRule = ApiSchemas["ScoringRuleResponse"];
export type ScoringRuleCreate = ApiSchemas["ScoringRuleCreateRequest"];
export type ScoringRuleUpdate = ApiSchemas["PatchedScoringRuleUpdateRequest"];
export type ScoringConfiguration = ApiSchemas["ScoringConfigurationResponse"];
export type ScoringConfigurationUpdate =
  ApiSchemas["ScoringConfigurationUpdateRequest"];
export type ScoreBatchResponse = ApiSchemas["ScoreBatchResponse"];
export type ImportResult = ApiSchemas["ImportResponse"];
export type ImportRowResult = ApiSchemas["RowResult"];
export type DuplicatePolicy = ApiSchemas["DuplicatePolicyEnum"];
export type ScoringField = ApiSchemas["FieldEnum"];
export type ScoringOperator = ApiSchemas["OperatorEnum"];
