import { supabase } from "./supabase";

export type KpiSummary = {
  total_live_establishments: number;
  critical_overdue_count: number;
  avg_composite_score: number;
  inspections_last_30_days: number;
  computed_at: string;
};

export type WorklistRow = {
  establishment_id: number;
  fhrs_id: number;
  business_name: string;
  type_name: string;
  risk_class: number;
  authority_name: string;
  postcode: string | null;
  latitude: number | null;
  longitude: number | null;
  last_real_inspection_date: string | null;
  composite_score: number;
  rating_component: number;
  recency_component: number;
  trajectory_delta: number;
  type_risk_weight: number;
  priority_band: "Critical Overdue" | "Elevated" | "Watch" | "Low Priority";
};

export type BoroughKpi = {
  authority_id: number;
  authority_name: string;
  total_live_establishments: number;
  pct_critical_overdue: number | null;
  pct_low_rated_0_to_2: number | null;
  avg_days_since_last_inspection: number | null;
  pct_inspected_in_last_12_months: number | null;
};

export type BoroughRatingRow = {
  authority_id: number;
  authority_name: string;
  rating_value: string;
  n_establishments: number;
};

export type BusinessTypeRow = {
  business_type_id: number;
  type_name: string;
  risk_class: number;
  count_establishments: number;
  avg_current_rating_numeric: number | null;
  pct_low_rated: number | null;
  avg_composite_score: number | null;
};

export type EstablishmentPoint = {
  establishment_id: number;
  business_name: string;
  type_name: string;
  authority_name: string;
  latitude: number;
  longitude: number;
  composite_score: number;
};

function unwrap<T>(label: string, payload: { data: T | null; error: { message: string } | null }): T {
  if (payload.error) {
    throw new Error(`${label}: ${payload.error.message}`);
  }
  if (payload.data == null) {
    throw new Error(`${label}: no data returned`);
  }
  return payload.data;
}

export async function getKpiSummary(): Promise<KpiSummary> {
  return unwrap(
    "v_kpi_summary",
    await supabase.from("v_kpi_summary").select("*").single(),
  );
}

export async function getWorklist(limit = 50): Promise<WorklistRow[]> {
  return unwrap(
    "v_priority_worklist",
    await supabase
      .from("v_priority_worklist")
      .select("*")
      .order("composite_score", { ascending: false })
      .order("business_name", { ascending: true })
      .limit(limit),
  );
}

export async function getBoroughKpis(): Promise<BoroughKpi[]> {
  return unwrap(
    "v_borough_kpis",
    await supabase
      .from("v_borough_kpis")
      .select("*")
      .order("authority_name", { ascending: true }),
  );
}

export async function getBoroughRatingDistribution(): Promise<BoroughRatingRow[]> {
  return unwrap(
    "v_borough_rating_distribution",
    await supabase.from("v_borough_rating_distribution").select("*"),
  );
}

export async function getBusinessTypeConcentrations(limit = 15): Promise<BusinessTypeRow[]> {
  return unwrap(
    "v_business_type_concentrations",
    await supabase
      .from("v_business_type_concentrations")
      .select("*")
      .order("pct_low_rated", { ascending: false, nullsFirst: false })
      .order("avg_composite_score", { ascending: false, nullsFirst: false })
      .limit(limit),
  );
}

export async function getEstablishmentPoints(): Promise<EstablishmentPoint[]> {
  const pageSize = 1000;
  const all: EstablishmentPoint[] = [];
  let from = 0;
  while (true) {
    const { data, error } = await supabase
      .from("v_establishment_points")
      .select("*")
      .range(from, from + pageSize - 1);
    if (error) throw new Error(`v_establishment_points: ${error.message}`);
    if (!data || data.length === 0) break;
    all.push(...(data as EstablishmentPoint[]));
    if (data.length < pageSize) break;
    from += pageSize;
  }
  return all;
}
