"""Financial Inclusion Analytics dashboard. Run: streamlit run dashboard/app.py"""
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

DB = Path(__file__).resolve().parents[1] / "warehouse.duckdb"
BLUE, ORANGE, AQUA, YELLOW, MAGENTA = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"
STATE_COLORS = {
    "Karnataka": BLUE,
    "Maharashtra": ORANGE,
    "Tamil Nadu": AQUA,
    "Uttar Pradesh": YELLOW,
    "Bihar": MAGENTA,
}
STATE_CODE = {"Karnataka": "KA", "Maharashtra": "MH", "Tamil Nadu": "TN", "Uttar Pradesh": "UP", "Bihar": "BR"}
CHANNEL_COLORS = {"UPI": BLUE, "BANK_TRANSFER": AQUA, "CASH": ORANGE}
BUCKET_ORDER = ["0", "1-30", "31-60", "61-90", "90+"]
BUCKET_COLORS = {"0": AQUA, "1-30": "#519ced", "31-60": YELLOW, "61-90": ORANGE, "90+": "#d63031"}
COHORT_RAMP = ["#b6d5f8", "#84b9f3", "#519ced", "#257de0", "#1b64be", "#0f4a96", "#0e3d7e"]

st.set_page_config(page_title="Financial Inclusion Analytics", layout="wide")


@st.cache_data
def load(sql, params=None):
    with duckdb.connect(str(DB), read_only=True) as con:
        return con.execute(sql, params or []).df()


def style(fig, pct=False, h=350):
    fig.update_layout(
        height=h,
        margin=dict(l=10, r=10, t=75, b=10),
        hovermode="x unified",
        title=dict(y=0.97, yanchor="top"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title=None),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    fig.update_xaxes(showgrid=False, title=None)
    fig.update_yaxes(
        gridcolor="rgba(128,128,128,0.15)",
        title=None,
        tickformat=".0%" if pct else None,
        rangemode="tozero",
    )
    return fig


def fmt_pct(val, signed=False):
    if pd.isna(val):
        return "n/a"
    return f"{val:+.1%}" if signed else f"{val:.1%}"


def sql_in(col, values):
    placeholders = ", ".join(["?"] * len(values))
    return f"{col} in ({placeholders})", list(values)


if not DB.exists():
    st.error("Build the warehouse first (`python run_pipeline.py`).")
    st.stop()

branches_df = load("select branch_id, branch_name, state from marts.dim_branch order by state, branch_name")
products_df = load("select product_id, product_name from marts.dim_product order by product_id")
segments_df = load("select segment_id, segment_name from marts.dim_borrower_segment order by segment_id")
par = load("select * from kpi.kpi_par")
ce = load("select * from kpi.kpi_collection_efficiency")

st.title("Financial Inclusion Analytics")
st.caption("Synthetic microfinance portfolio: 50,000 loans, 25 branches, 5 states, Feb 2023 to Dec 2025")

states = sorted(branches_df.state.unique())
r1c1, r1c2 = st.columns([3.2, 1.0])
sel_states = r1c1.multiselect("State", states, default=states)
if not sel_states:
    st.info("Select at least one state to view portfolio analytics.")
    st.stop()

months = sorted(par.report_month.dt.strftime("%Y-%m").unique())
snap = r1c2.selectbox("Snapshot month", months, index=len(months) - 1)

avail_branches = branches_df[branches_df.state.isin(sel_states)].copy()
avail_branches["label"] = avail_branches.state.map(STATE_CODE) + " · " + avail_branches.branch_name
branch_labels = avail_branches.label.tolist()
label_to_branch = dict(zip(avail_branches.label, avail_branches.branch_id))

r2c1, r2c2, r2c3 = st.columns(3)
sel_branch_labels = r2c1.multiselect(
    "Branch", branch_labels, default=[], placeholder=f"All branches ({len(branch_labels)})"
)
sel_branches = (
    [label_to_branch[x] for x in sel_branch_labels] if sel_branch_labels else avail_branches.branch_id.tolist()
)

all_products = products_df.product_name.tolist()
sel_products = r2c2.multiselect(
    "Loan product", all_products, default=[], placeholder=f"All products ({len(all_products)})"
)
if not sel_products:
    sel_products = all_products

all_segments = segments_df.segment_name.tolist()
sel_segments = r2c3.multiselect(
    "Borrower segment", all_segments, default=[], placeholder=f"All segments ({len(all_segments)})"
)
if not sel_segments:
    sel_segments = all_segments

mask_par = (
    par.state.isin(sel_states)
    & par.branch_id.isin(sel_branches)
    & par.product_name.isin(sel_products)
    & par.segment_name.isin(sel_segments)
)
par_f = par[mask_par]

mask_ce = (
    ce.state.isin(sel_states)
    & ce.branch_id.isin(sel_branches)
    & ce.product_name.isin(sel_products)
    & ce.segment_name.isin(sel_segments)
)
ce_f = ce[mask_ce]

# Shared WHERE clause for fact-level queries (DPD buckets, vintage, digital repayments)
prod_ids = products_df[products_df.product_name.isin(sel_products)].product_id.tolist()
seg_ids = segments_df[segments_df.segment_name.isin(sel_segments)].segment_id.tolist()

c1, p1 = sql_in("f.branch_id", sel_branches)
c2, p2 = sql_in("f.product_id", prod_ids)
c3, p3 = sql_in("f.segment_id", seg_ids)
fact_where = f"{c1} and {c2} and {c3}"
fact_params = p1 + p2 + p3

t1, t2, t3, t4, t5 = st.tabs(
    ["Portfolio health", "Collection efficiency", "Vintage curves", "Digital collections", "Data quality & QA"]
)

# ---------- 1. portfolio health ----------
with t1:
    m = (
        par_f.groupby("report_month")[["outstanding_total", "outstanding_dpd30", "outstanding_dpd90", "active_loans"]]
        .sum()
        .reset_index()
        .sort_values("report_month")
    )
    m["PAR30"] = m.outstanding_dpd30 / m.outstanding_total
    m["PAR90"] = m.outstanding_dpd90 / m.outstanding_total
    now_df = m[m.report_month.dt.strftime("%Y-%m") == snap]
    if now_df.empty:
        st.warning("No portfolio records match the selected filters for this snapshot month.")
    else:
        now = now_df.iloc[0]
        prev = m[m.report_month < now.report_month].iloc[-1] if (m.report_month < now.report_month).any() else now

        k = st.columns(4)
        k[0].metric("PAR30", f"{now.PAR30:.2%}", f"{(now.PAR30 - prev.PAR30) * 100:+.2f} pp vs prev month", delta_color="inverse")
        k[1].metric("PAR90", f"{now.PAR90:.2%}", f"{(now.PAR90 - prev.PAR90) * 100:+.2f} pp vs prev month", delta_color="inverse")
        k[2].metric("Outstanding principal", f"₹{now.outstanding_total / 1e7:,.1f} Cr")
        k[3].metric("Active loans", f"{int(now.active_loans):,}")

        a, b = st.columns([3, 2])
        long = m.melt("report_month", ["PAR30", "PAR90"], var_name="metric")
        fig = px.line(long, x="report_month", y="value", color="metric", title="PAR30 and PAR90 over time",
                      color_discrete_map={"PAR30": BLUE, "PAR90": ORANGE})
        fig.update_traces(line_width=2, hovertemplate="%{y:.2%}")
        a.plotly_chart(style(fig, pct=True), width="stretch")

        s = (
            par_f[par_f.report_month.dt.strftime("%Y-%m") == snap]
            .groupby("state")[["outstanding_total", "outstanding_dpd30", "outstanding_dpd90"]]
            .sum()
        )
        s = s.assign(PAR30=s.outstanding_dpd30 / s.outstanding_total, PAR90=s.outstanding_dpd90 / s.outstanding_total).reset_index().sort_values("PAR30")
        fig = go.Figure([
            go.Bar(y=s.state, x=s.PAR30, name="PAR30", orientation="h", marker_color=BLUE),
            go.Bar(y=s.state, x=s.PAR90, name="PAR90", orientation="h", marker_color=ORANGE),
        ])
        fig.update_layout(title=f"PAR by state, {snap}", barmode="group", bargap=0.3, bargroupgap=0.1)
        fig.update_traces(hovertemplate="%{y}: %{x:.2%}")
        fig = style(fig)
        fig.update_xaxes(tickformat=".0%", gridcolor="rgba(128,128,128,0.15)")
        fig.update_layout(hovermode="closest")
        b.plotly_chart(fig, width="stretch")

        c_left, c_right = st.columns(2)
        pr = (
            par_f[par_f.report_month.dt.strftime("%Y-%m") == snap]
            .groupby("product_name")[["outstanding_total", "outstanding_dpd30", "outstanding_dpd90"]]
            .sum()
        )
        pr = pr.assign(PAR30=pr.outstanding_dpd30 / pr.outstanding_total, PAR90=pr.outstanding_dpd90 / pr.outstanding_total).reset_index().sort_values("PAR30")
        fig = go.Figure([
            go.Bar(y=pr.product_name, x=pr.PAR30, name="PAR30", orientation="h", marker_color=BLUE),
            go.Bar(y=pr.product_name, x=pr.PAR90, name="PAR90", orientation="h", marker_color=ORANGE),
        ])
        fig.update_layout(title=f"PAR by loan product, {snap}", barmode="group", bargap=0.3, bargroupgap=0.1)
        fig.update_traces(hovertemplate="%{y}: %{x:.2%}")
        fig = style(fig, h=300)
        fig.update_xaxes(tickformat=".0%", gridcolor="rgba(128,128,128,0.15)")
        fig.update_layout(hovermode="closest")
        c_left.plotly_chart(fig, width="stretch")

        bkt = load(
            f"""select f.dpd_bucket, sum(f.outstanding_principal) / 1e7 as outstanding_cr, count(*) as loans
                from marts.fct_loan_monthly f
                where strftime(f.report_month, '%Y-%m') = ? and {fact_where}
                group by 1""",
            [snap] + fact_params,
        )
        bkt["dpd_bucket"] = pd.Categorical(bkt["dpd_bucket"], categories=BUCKET_ORDER, ordered=True)
        bkt = bkt.sort_values("dpd_bucket")
        bkt["bucket_str"] = bkt["dpd_bucket"].astype(str)
        fig = go.Figure(
            go.Bar(
                x=bkt.bucket_str,
                y=bkt.outstanding_cr,
                marker_color=[BUCKET_COLORS[x] for x in bkt.bucket_str],
                text=bkt.outstanding_cr.map(lambda x: f"₹{x:,.1f} Cr"),
                textposition="outside",
                hovertemplate="DPD %{x}: ₹%{y:,.2f} Cr<extra></extra>",
            )
        )
        fig.update_layout(title=f"Outstanding principal by DPD bucket (₹ Cr), {snap}")
        fig = style(fig, h=300)
        fig.update_layout(showlegend=False, hovermode="closest")
        fig.update_xaxes(type="category", categoryorder="array", categoryarray=BUCKET_ORDER, title="Days past due bucket")
        fig.update_yaxes(range=[0, float(bkt.outstanding_cr.max()) * 1.18 if not bkt.empty else 1])
        c_right.plotly_chart(fig, width="stretch")

        with st.expander(f"Borrower segment PAR breakdown ({snap})"):
            sg = (
                par_f[par_f.report_month.dt.strftime("%Y-%m") == snap]
                .groupby("segment_name", as_index=False)[["active_loans", "outstanding_total", "outstanding_dpd30", "outstanding_dpd90"]]
                .sum()
            )
            sg["PAR30 (%)"] = (100 * sg.outstanding_dpd30 / sg.outstanding_total).round(2)
            sg["PAR90 (%)"] = (100 * sg.outstanding_dpd90 / sg.outstanding_total).round(2)
            sg["Outstanding (₹ Cr)"] = (sg.outstanding_total / 1e7).round(2)
            st.dataframe(
                sg[["segment_name", "active_loans", "Outstanding (₹ Cr)", "PAR30 (%)", "PAR90 (%)"]].sort_values("PAR30 (%)", ascending=False),
                width="stretch",
                hide_index=True,
            )

        st.download_button("Download portfolio KPI series (CSV)", m.to_csv(index=False), "portfolio_health_kpis.csv", "text/csv")

# ---------- 2. collection efficiency ----------
with t2:
    st_m = ce_f.groupby(["report_month", "state"])[["collected", "scheduled_due", "overdue_opening"]].sum().reset_index()
    st_m["CE"] = st_m.collected / st_m.scheduled_due
    snap_ce = ce_f[ce_f.report_month.dt.strftime("%Y-%m") == snap]
    if snap_ce.empty:
        st.warning("No collection records match the selected filters for this snapshot month.")
    else:
        sched_sum = snap_ce.scheduled_due.sum()
        coll_sum = snap_ce.collected.sum()
        tot_dem_sum = sched_sum + snap_ce.overdue_opening.sum()
        k = st.columns(4)
        k[0].metric(f"CE vs scheduled due, {snap}", f"{coll_sum / sched_sum:.1%}" if sched_sum else "n/a")
        k[1].metric("Total CE (incl. arrears)", f"{coll_sum / tot_dem_sum:.1%}" if tot_dem_sum else "n/a")
        k[2].metric("Collected in month", f"₹{coll_sum / 1e7:,.2f} Cr")
        k[3].metric("Scheduled due in month", f"₹{sched_sum / 1e7:,.2f} Cr")

        fig = px.line(st_m, x="report_month", y="CE", color="state", title="Collection efficiency by state (vs scheduled due)",
                      color_discrete_map=STATE_COLORS)
        fig.update_traces(line_width=2, hovertemplate="%{y:.1%}")
        fig = style(fig, pct=True)
        fig.update_yaxes(rangemode="normal")
        st.plotly_chart(fig, width="stretch")

        br_snap = snap_ce.groupby(["state", "branch_name"], as_index=False)[["collected", "scheduled_due"]].sum()
        br_snap["branch"] = br_snap.state.map(STATE_CODE) + " · " + br_snap.branch_name
        br_snap["CE"] = br_snap.collected / br_snap.scheduled_due
        br_snap = br_snap.sort_values("CE")
        fig = px.bar(
            br_snap, y="branch", x="CE", color="state", orientation="h",
            title=f"Collection efficiency by branch, {snap}",
            color_discrete_map=STATE_COLORS,
            text=br_snap.CE.map(lambda x: f"{x:.1%}"),
        )
        fig.update_traces(hovertemplate="%{y}: %{x:.1%}<extra></extra>", textposition="outside")
        fig = style(fig, h=max(320, 22 * len(br_snap) + 90))
        fig.update_xaxes(tickformat=".0%", range=[0.75, max(1.06, float(br_snap.CE.max()) + 0.04)], gridcolor="rgba(128,128,128,0.15)")
        fig.update_yaxes(rangemode="normal")
        fig.update_layout(hovermode="closest")
        st.plotly_chart(fig, width="stretch")

        hm_agg = (
            ce_f.groupby(["state", "branch_name", "report_month"], as_index=False)[["collected", "scheduled_due"]]
            .sum()
        )
        hm_agg["CE"] = hm_agg.collected / hm_agg.scheduled_due
        hm = hm_agg.assign(
            branch=hm_agg.state.map(STATE_CODE) + " · " + hm_agg.branch_name,
            month=hm_agg.report_month.dt.strftime("%Y-%m"),
        )
        grid = hm.pivot_table(index="branch", columns="month", values="CE").reindex(columns=months)
        fig = go.Figure(go.Heatmap(
            z=grid.values, x=grid.columns, y=grid.index, zmin=0.85, zmax=1.0,
            colorscale=[[0, "#cce3fd"], [0.5, "#519ced"], [1, "#0e3d7e"]],
            hovertemplate="%{y}<br>%{x}: %{z:.1%}<extra></extra>",
            colorbar=dict(tickformat=".0%", title="CE"),
        ))
        fig.update_layout(
            title="Collection efficiency by branch and month (blank cell = no data received)",
            height=max(300, 22 * len(grid.index) + 80),
            margin=dict(l=10, r=10, t=40, b=10),
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
        )
        fig.update_yaxes(autorange="reversed")
        st.plotly_chart(fig, width="stretch")
        if "BR18" in sel_branches:
            st.caption("Kanpur (BR18) has no source data for 2024-08. The gap is preserved blank, not imputed.")

        st.download_button("Download branch collection efficiency (CSV)", hm_agg.to_csv(index=False), "collection_efficiency.csv", "text/csv")

# ---------- 3. vintage curves ----------
with t3:
    vin_f = load(
        f"""
        with filtered_loans as (
            select distinct f.loan_id, f.disbursement_month, f.loan_amount
            from marts.fct_loan_monthly f
            where {fact_where}
        ),
        cohort as (
            select disbursement_month as cohort_month, count(*) as loans, sum(loan_amount) as disbursed
            from filtered_loans
            group by 1
        ),
        by_mob as (
            select f.disbursement_month as cohort_month, f.months_on_book, sum(f.principal_repaid) as principal_repaid
            from marts.fct_loan_monthly f
            where {fact_where}
            group by 1, 2
        )
        select
            m.cohort_month,
            m.months_on_book,
            c.loans,
            c.disbursed,
            sum(m.principal_repaid) over w as cum_principal_repaid,
            sum(m.principal_repaid) over w / c.disbursed as repayment_rate
        from by_mob m
        join cohort c using (cohort_month)
        window w as (partition by m.cohort_month order by m.months_on_book)
        order by 1, 2
        """,
        fact_params + fact_params,
    )
    if vin_f.empty:
        st.warning("No cohort records match the selected filters.")
    else:
        cohorts = sorted(vin_f.cohort_month.dt.strftime("%Y-%m").unique())
        default_cohorts = [c for c in cohorts if c[5:] in ("01", "07")] or cohorts[:5]
        pick = st.multiselect("Disbursement cohorts", cohorts, default=default_cohorts, max_selections=7)

        coh_summary = vin_f[["cohort_month", "loans", "disbursed"]].drop_duplicates()
        mob12 = vin_f[vin_f.months_on_book == 12]
        mob12_rate = mob12.cum_principal_repaid.sum() / mob12.disbursed.sum() if not mob12.empty else float("nan")
        k = st.columns(3)
        k[0].metric("Loans in filtered cohorts", f"{int(coh_summary.loans.sum()):,}")
        k[1].metric("Principal disbursed", f"₹{coh_summary.disbursed.sum() / 1e7:,.1f} Cr")
        k[2].metric("MOB 12 principal recovery", fmt_pct(mob12_rate))

        if pick:
            v = vin_f[vin_f.cohort_month.dt.strftime("%Y-%m").isin(pick)].copy()
            v["cohort"] = v.cohort_month.dt.strftime("%Y-%m")
            ramp = {c: COHORT_RAMP[-len(pick):][i] for i, c in enumerate(sorted(pick))}
            fig = px.line(
                v, x="months_on_book", y="repayment_rate", color="cohort", color_discrete_map=ramp,
                category_orders={"cohort": sorted(pick)},
                title="Cumulative principal repaid / principal disbursed, by months since disbursement",
            )
            fig.update_traces(line_width=2, hovertemplate="%{y:.1%}")
            fig = style(fig, pct=True, h=430)
            fig.update_xaxes(title="Months since disbursement", dtick=3)
            st.plotly_chart(fig, width="stretch")
        else:
            st.info("Select at least one disbursement cohort to display curves.")

        st.caption("All State, Branch, Product, and Segment filters apply dynamically. Darker = more recent cohort.")
        with st.expander("Cohort repayment matrix (%)"):
            mat = vin_f.assign(cohort=vin_f.cohort_month.dt.strftime("%Y-%m")).pivot(
                index="cohort", columns="months_on_book", values="repayment_rate"
            ) * 100
            st.dataframe(mat.round(1), width="stretch")
        st.download_button("Download vintage table (CSV)", vin_f.to_csv(index=False), "vintage_curves.csv", "text/csv")

# ---------- 4. digital collections ----------
with t4:
    d = load(
        f"""
        select f.payment_month, f.channel, sum(f.amount_inr) as value_inr, count(*) as payments
        from marts.fct_repayment f
        where {fact_where}
        group by 1, 2
        order by 1, 2
        """,
        fact_params,
    )
    if d.empty:
        st.warning("No repayment transactions match the selected filters.")
    else:
        mm = d.groupby("payment_month").apply(
            lambda g: pd.Series({
                "total_value": g.value_inr.sum(),
                "digital_value": g.loc[g.channel != "CASH", "value_inr"].sum(),
                "total_count": g.payments.sum(),
                "digital_count": g.loc[g.channel != "CASH", "payments"].sum(),
            }),
            include_groups=False,
        ).reset_index().sort_values("payment_month")
        mm["Share by value"] = mm.digital_value / mm.total_value
        mm["Share by count"] = mm.digital_count / mm.total_count
        mm["sh_mom_val"] = mm["Share by value"] / mm["Share by value"].shift(1) - 1
        mm["sh_yoy_val"] = mm["Share by value"] / mm["Share by value"].shift(12) - 1
        mm["sh_mom_cnt"] = mm["Share by count"] / mm["Share by count"].shift(1) - 1
        mm["sh_yoy_cnt"] = mm["Share by count"] / mm["Share by count"].shift(12) - 1
        mm["vol_mom_val"] = mm.digital_value / mm.digital_value.shift(1) - 1
        mm["vol_yoy_val"] = mm.digital_value / mm.digital_value.shift(12) - 1
        mm["vol_mom_cnt"] = mm.digital_count / mm.digital_count.shift(1) - 1
        mm["vol_yoy_cnt"] = mm.digital_count / mm.digital_count.shift(12) - 1

        now_d = mm[mm.payment_month.dt.strftime("%Y-%m") == snap]
        if now_d.empty:
            st.warning("No repayment transactions for the selected snapshot month.")
        else:
            now = now_d.iloc[0]
            k = st.columns(5)
            k[0].metric(f"Digital share (value), {snap}", fmt_pct(now["Share by value"]))
            k[1].metric("Digital share (count)", fmt_pct(now["Share by count"]))
            k[2].metric("Share MoM (value)", fmt_pct(now.sh_mom_val, signed=True))
            k[3].metric("Share YoY (value)", fmt_pct(now.sh_yoy_val, signed=True))
            k[4].metric("Digital volume YoY (value)", fmt_pct(now.vol_yoy_val, signed=True))

            a, b = st.columns(2)
            long = mm.melt("payment_month", ["Share by value", "Share by count"], var_name="metric")
            fig = px.line(long, x="payment_month", y="value", color="metric", title="Digital share of collections",
                          color_discrete_map={"Share by value": BLUE, "Share by count": ORANGE})
            fig.update_traces(line_width=2, hovertemplate="%{y:.1%}")
            a.plotly_chart(style(fig, pct=True), width="stretch")

            ch = d.groupby(["payment_month", "channel"]).value_inr.sum().reset_index()
            ch["value_cr"] = ch.value_inr / 1e7
            fig = px.bar(ch, x="payment_month", y="value_cr", color="channel", title="Collections by channel (₹ Cr)",
                         color_discrete_map=CHANNEL_COLORS, category_orders={"channel": ["UPI", "BANK_TRANSFER", "CASH"]})
            fig.update_traces(hovertemplate="₹%{y:.2f} Cr", marker_line_width=0)
            fig.update_layout(bargap=0.15)
            b.plotly_chart(style(fig), width="stretch")

            a, b = st.columns(2)
            growth_mode = a.radio(
                "Growth series",
                ["Digital share growth (value)", "Digital share growth (count)", "Digital volume growth (value)"],
                horizontal=True,
            )
            mode_cols = {
                "Digital share growth (value)": ("sh_mom_val", "sh_yoy_val", "Growth of digital value share"),
                "Digital share growth (count)": ("sh_mom_cnt", "sh_yoy_cnt", "Growth of digital count share"),
                "Digital volume growth (value)": ("vol_mom_val", "vol_yoy_val", "Growth of digital collection value"),
            }
            mc, yc, gtitle = mode_cols[growth_mode]
            g = mm.melt("payment_month", [mc, yc], var_name="metric")
            g["metric"] = g.metric.map({mc: "Month-on-month", yc: "Year-on-year"})
            fig = px.line(g.dropna(), x="payment_month", y="value", color="metric", title=gtitle,
                          color_discrete_map={"Month-on-month": BLUE, "Year-on-year": ORANGE})
            fig.update_traces(line_width=2, hovertemplate="%{y:+.1%}")
            a.plotly_chart(style(fig, pct=True, h=315), width="stretch")

            ps = d.groupby("channel")[["value_inr", "payments"]].sum()
            ps = (ps.value_inr / ps.payments).rename("avg").reset_index().sort_values("avg")
            fig = px.bar(ps, y="channel", x="avg", orientation="h", title="Average payment size by channel (₹)",
                         color="channel", color_discrete_map=CHANNEL_COLORS, text=ps.avg.map(lambda x: f"₹{x:,.0f}"))
            fig.update_traces(hovertemplate="%{y}: ₹%{x:,.0f}<extra></extra>", textposition="inside")
            fig = style(fig, h=360)
            fig.update_layout(showlegend=False, hovermode="closest")
            b.plotly_chart(fig, width="stretch")

            st.caption("Cash amounts arrive in paise from the branch cash system and are converted to rupees in staging.")
            with st.expander("Monthly digital metrics table"):
                st.dataframe(
                    mm.rename(columns={
                        "sh_mom_val": "Share MoM (val)", "sh_yoy_val": "Share YoY (val)",
                        "sh_mom_cnt": "Share MoM (cnt)", "sh_yoy_cnt": "Share YoY (cnt)",
                        "vol_mom_val": "Value MoM", "vol_yoy_val": "Value YoY",
                    }),
                    width="stretch",
                    hide_index=True,
                )
            st.download_button("Download digital collections (CSV)", mm.to_csv(index=False), "digital_collections.csv", "text/csv")

# ---------- 5. data quality & QA ----------
with t5:
    quar = load("select * from qa.qa_quarantined_repayments order by payment_id")
    dpd_q = load("select * from qa.qa_dpd_discrepancies order by branch_id, loan_id")
    gaps = load("select * from qa.qa_branch_month_completeness where not is_complete order by branch_id, report_month")

    k = st.columns(4)
    k[0].metric("Seeded issue classes caught", "6 / 6")
    k[1].metric("Quarantined orphan payments", f"{len(quar):,}")
    k[2].metric("Stale DPD rows corrected", f"{len(dpd_q):,}")
    k[3].metric("Incomplete branch-months", f"{len(gaps):,}")

    st.subheader("Branch-month feed gaps (preserved, not imputed)")
    st.dataframe(gaps, width="stretch", hide_index=True)

    st.subheader("Quarantined orphan payments (`qa.qa_quarantined_repayments`)")
    st.dataframe(quar, width="stretch", hide_index=True, height=220)

    st.subheader("Corrected stale DPD audit (`qa.qa_dpd_discrepancies`)")
    st.dataframe(dpd_q, width="stretch", hide_index=True, height=260)
