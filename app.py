import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st


#page setup and shared settings

st.set_page_config(page_title="IOLP Dashboard", layout="wide")

#same colors on every chart
BLUE = "#257de0"
ORANGE = "#f47230"
GREY = "#9c9c9c"

#assigning colors to three categories of empty buildings
STATUS = ["Fully used", "Partly empty (under 25%)", "Mostly empty (25% or more)"]
STATUS_COLOURS = {STATUS[0]: "#c8c8c8", STATUS[1]: "#6baed6", STATUS[2]: "#08519c"}

AGE_ORDER = ["Pre-1950", "1950-1979", "1980-1999", "2000+"]
AGE_LABELS = {"Pre-1950": "Before 1950", "1950-1979": "1950-1979",
              "1980-1999": "1980-1999", "2000+": "2000 onwards"}

#assigning shorter names
area = "Building Rentable Square Feet"
available = "Available Square Feet"




#loading the clean data from csv and caching so it only loaded once

@st.cache_data
def load_data():
    df = pd.read_csv("iolp_cleaned.csv")
    df["Region"] = "Region " + df["GSA Region"].astype(str)
    #vacancy rate for only owned buildings
    df["status"] = pd.cut(df["vacancy_rate"], bins=[-1, 0, 0.25, 1.01], labels=STATUS).astype(str)
    return df


df = load_data()

#the dashboard only uses owned building data as these building only have rentable space
owned = df[(df["Owned or Leased"] == "OWNED") & (df[area] > 0)].copy()



# creating helper functions
def vacancy_per(data):
    #vacancy percentage of empty is: empty space / total space.
    total = data[area].sum()
    return data[available].sum() / total * 100 if total > 0 else float("nan")


def vacancy_by(data, group_col):
    #vacancy percentage by region
    g = data.groupby(group_col, observed=True).agg(
        buildings=(area, "size"),
        total_space=(area, "sum"),
        empty_space=(available, "sum"),
    ).reset_index()
    g["empty_per"] = g["empty_space"] / g["total_space"] * 100
    return g

#showing square feet in easy format so readability is good
def millions(x):
    return f"{x / 1e6:.1f}M" if x >= 1e6 else f"{x / 1e3:.0f}k"


def lollipop(data, x, y, title, x_title, labels):
    fig = go.Figure()
    for _, r in data.iterrows():
        fig.add_trace(go.Scatter(x=[0, r[x]], y=[r[y], r[y]], mode="lines",
                                 line=dict(color=GREY, width=2),
                                 showlegend=False, hoverinfo="skip"))
    fig.add_trace(go.Scatter(
        x=data[x], y=data[y], mode="markers+text", text=labels, textposition="middle right",
        marker=dict(color=BLUE, size=14, line=dict(color="white", width=2)),
        showlegend=False, hovertemplate="%{y}: %{text}<extra></extra>",
    ))
    fig.update_layout(title=title, xaxis_title=x_title)
    fig.update_yaxes(categoryorder="array", categoryarray=list(data[y]))
    fig.update_xaxes(range=[0, data[x].max() * 1.4])  # room for the value labels
    return fig

#creating same style for the charts
def style(fig, height=420):
    fig.update_layout(
        template="plotly_white", height=height,
        margin=dict(l=10, r=10, t=60, b=10),
        font=dict(size=14), title_font=dict(size=17),
        hoverlabel=dict(bgcolor="white", bordercolor="#c8c8c8",
        font=dict(color="#191919", size=14)),
        barcornerradius=4,
    )
    fig.update_xaxes(showgrid=False)
    return fig

#creating explaning function under every chart
def explain(text):
    st.markdown(f" **What this tells GSA:** {text}")




#creating filter for the sidebar so every chart react to any changes
st.sidebar.title("Filters")
st.sidebar.caption("Leave a filter empty to show everything.")

sel_regions = st.sidebar.multiselect("GSA Region", sorted(owned["GSA Region"].unique()),
                                     help="GSA manages its buildings in 11 regions.")
sel_states = st.sidebar.multiselect("State", sorted(owned["State"].unique()))
sel_ages = st.sidebar.multiselect("When built", AGE_ORDER, format_func=lambda a: AGE_LABELS[a])

with st.sidebar.expander("Advanced: data decisions"):
    exclude_outliers = st.checkbox(
        "Leave out very large buildings",
        help="Buildings above about 193,000 sq ft (IQR outliers). They are real, but they "
             "dominate the totals.",
    )

f = owned.copy()
if sel_regions:
    f = f[f["GSA Region"].isin(sel_regions)]
if sel_states:
    f = f[f["State"].isin(sel_states)]
if sel_ages:
    f = f[f["age_band"].isin(sel_ages)]
if exclude_outliers:
    f = f[~f["large_building_outlier"]]


# 5. Header and headline numbers

st.title("IOLP Empty Space Dashboard")
st.markdown("IOLP = Inventory of Owned and Leased Properties.")
st.markdown("GSA pays to run federal buildings that are partly empty. "
            "**Where is the empty space, and where should GSA act first?**")

if f.empty:
    st.warning("No buildings match these filters. Remove some filters on the left.")
    st.stop()

mostly_empty = f[f["status"] == STATUS[2]]
k1, k2, k3, k4 = st.columns(4)
k1.metric("Owned buildings", f"{len(f):,}")
k2.metric("Empty space", f"{millions(f[available].sum())} sq ft")
k3.metric("Share of space that is empty", f"{vacancy_per(f):.1f}%")
k4.metric("Mostly empty buildings", f"{len(mostly_empty):,}",
          help="Buildings where 25% or more of the space is empty.")

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "1. Where is the empty space?",
    "2. Are older buildings emptier?",
    "3. Is it just a few buildings?",
    "4. How many are mostly empty?",
    "Checks and notes",
])


#tab 1 answers the first question where is the empty space
with tab1:
    st.header("Question 1. Which regions and states have the most empty space?")
    c1, c2 = st.columns(2)

    with c1:
        reg = vacancy_by(f, "Region").sort_values("empty_per")
        top = reg.iloc[-1]
        fig = lollipop(reg, "empty_per", "Region",
                       f"{top['Region']} has the highest share of empty space ({top['empty_per']:.0f}%)",
                       "Share of space that is empty (%)",
                       labels=[f"{v:.0f}%" for v in reg["empty_per"]])
        if len(reg) > 1:
            fig.add_vline(x=vacancy_per(f), line_dash="dot", line_color=GREY,
                          annotation_text=f"Average {vacancy_per(f):.0f}%")
        st.plotly_chart(style(fig), width="stretch")
        explain(f"in {top['Region']}, about {top['empty_per']:.0f} in every 100 sq ft is empty, "
                "so its buildings are used the least efficiently.")

    with c2:
        states = vacancy_by(f, "State")
        states = states[states["empty_space"] > 0].sort_values("empty_space", ascending=False)
        if not states.empty:
            top_s = states.iloc[0]

            #keeping the 12 biggest states adn grouped all the other state
            if len(states) > 12:
                other = pd.DataFrame([{"State": f"Other {len(states) - 12} states",
                                       "empty_space": states["empty_space"].iloc[12:].sum()}])
                states = pd.concat([states.head(12), other], ignore_index=True)
            states["label"] = states["State"] + "<br>" + states["empty_space"].apply(millions) + " sq ft"
            
            #darker blue color means more empty space all the other state is denoted by grey color
            is_other = states["State"].str.startswith("Other")
            real = states.loc[~is_other, "empty_space"]
            scaled = 0.3 + 0.7 * (real - real.min()) / max(real.max() - real.min(), 1)
            colours = px.colors.sample_colorscale("Blues", scaled.tolist())
            colours = colours + ["#d9d9d9"] * int(is_other.sum())
            fig = go.Figure(go.Treemap(
                labels=states["label"], parents=[""] * len(states), values=states["empty_space"],
                marker=dict(colors=colours, line=dict(color="white", width=2)),
                textfont_size=15, hovertemplate="%{label}<extra></extra>",
            ))
            fig.update_layout(
                title=f"{top_s['State']} holds the most empty space ({millions(top_s['empty_space'])} sq ft)")
            st.plotly_chart(style(fig), width="stretch")
            share = top_s["empty_space"] / states["empty_space"].sum() * 100
            explain(f"bigger box = more empty space. {top_s['State']} alone holds "
                    f"{share:.0f}% of all the empty space shown.")

    st.subheader("Where are the buildings with empty space?")
    m = f[f[available] > 0].copy()
    m["Empty space"] = m[available].apply(millions) + " sq ft"
    m["Share empty"] = (m["vacancy_rate"] * 100).round(0).astype(int).astype(str) + "%"
    fig = px.scatter_geo(
        m, lat="Latitude", lon="Longitude", size=available, size_max=30,
        hover_name="Real Property Asset Name",
        hover_data={"City": True, "State": True, "Empty space": True, "Share empty": True,
                    available: False, "Latitude": False, "Longitude": False},
        scope="usa", color_discrete_sequence=[BLUE],
        title="Each dot is a building with empty space. Bigger dot = more empty space",
    )
    fig.update_traces(marker=dict(opacity=0.6, line=dict(width=1, color="white")))
    st.plotly_chart(style(fig, height=520), width="stretch")
    if not m.empty:
        city = m.groupby("City")[available].sum().sort_values(ascending=False)
        explain(f"the biggest dots cluster in a few cities. {city.index[0].title()} alone has "
                f"{city.iloc[0] / city.sum() * 100:.0f}% of the empty space shown, so the problem "
                "is concentrated in a few places rather than spread evenly.")

#tab 2 answers the second question are older building more empty than the newer ones
with tab2:
    st.header("Question 2. Do older buildings have more empty space than newer ones?")
    aged = f[f["age_band"].isin(AGE_ORDER)].copy()
    if aged.empty:
        st.info("No buildings with a construction date in this selection.")
    else:
        aged["Built"] = aged["age_band"].map(AGE_LABELS)
        built_order = [AGE_LABELS[a] for a in AGE_ORDER]
        c1, c2 = st.columns(2)

        with c1:
            age = vacancy_by(aged, "Built")
            age["Built"] = pd.Categorical(age["Built"], built_order, ordered=True)
            age = age.sort_values("Built")
            first, last = age.iloc[0], age.iloc[-1]
            fig = px.line(
                age, x="Built", y="empty_per", markers=True,
                text=age["empty_per"].round(0).astype(int).astype(str) + "%",
                title=f"Share of space empty: {first['empty_per']:.0f}% ({first['Built']}) "
                      f"vs {last['empty_per']:.0f}% ({last['Built']})",
                labels={"empty_per": "Share of space that is empty (%)", "Built": "When built"},
                color_discrete_sequence=[BLUE],
            )
            fig.update_traces(line_width=3, marker_size=12, textposition="top center",
                              hovertemplate="%{x}: %{y:.1f}% empty<extra></extra>")
            fig.update_yaxes(range=[0, age["empty_per"].max() * 1.3])
            st.plotly_chart(style(fig), width="stretch")
            if first["empty_per"] > last["empty_per"]:
                explain(f"the line goes down from left to right: buildings from {first['Built'].lower()} "
                        f"are {first['empty_per']:.0f}% empty, compared with {last['empty_per']:.0f}% "
                        f"for buildings from {last['Built'].lower()}. Older buildings waste more space.")
            else:
                explain("in this selection, older buildings are not emptier than newer ones.")

        with c2:
            mix = aged.groupby(["Built", "status"]).size().reset_index(name="buildings")
            mix["share"] = mix["buildings"] / mix.groupby("Built")["buildings"].transform("sum") * 100
            old_me = mix[(mix["Built"] == built_order[0]) & (mix["status"] == STATUS[2])]["share"].sum()
            new_me = mix[(mix["Built"] == built_order[-1]) & (mix["status"] == STATUS[2])]["share"].sum()
            fig = px.bar(
                mix, y="Built", x="share", color="status", orientation="h",
                text=mix["share"].round(0).astype(int).astype(str) + "%",
                category_orders={"Built": built_order, "status": STATUS},
                color_discrete_map=STATUS_COLOURS,
                title=f"{old_me:.0f}% of old buildings are mostly empty, vs {new_me:.0f}% of new ones",
                labels={"share": "% of buildings", "Built": "When built", "status": ""},
            )
            fig.update_traces(hovertemplate="%{y}: %{x:.0f}%<extra></extra>",
                              textposition="inside", insidetextanchor="middle")
            fig.update_layout(barmode="stack", legend=dict(orientation="h", y=-0.2))
            st.plotly_chart(style(fig), width="stretch")
            explain("dark blue = mostly empty buildings. The dark blue part is biggest for "
                    "old buildings, so these are the first ones to modernise, combine or sell.")

#tab 3 anserts the third question are the empty space found in just a few buildings or is it spread across many buildings
with tab3:
    st.header("Q3. Is the empty space found in just a few buildings?")
    ranked = f.sort_values(available, ascending=False).reset_index(drop=True)
    total_empty = ranked[available].sum()
    if total_empty == 0:
        st.info("No empty space in this selection.")
    else:
        n_half = int((ranked[available].cumsum() / total_empty < 0.5).sum() + 1)
        c1, c2 = st.columns(2)

        with c1:
            n = len(ranked)
            top10 = ranked[available].head(10).sum()
            next40 = ranked[available].iloc[10:50].sum()
            rest = ranked[available].iloc[50:].sum()
            groups = pd.DataFrame({
                "Group": ["Top 10 buildings", "Next 40 buildings", f"All other {max(n - 50, 0):,} buildings"],
                "Empty space": [top10, next40, rest],
            })
            groups = groups[groups["Empty space"] > 0]
            top50_share = (top10 + next40) / total_empty * 100
            fig = px.pie(
                groups, names="Group", values="Empty space", hole=0.55,
                title=f"Just 50 buildings hold {top50_share:.0f}% of all empty space",
                color_discrete_sequence=["#08519c", "#6baed6", "#c8c8c8"],
            )
            fig.update_traces(sort=False, textinfo="percent", textfont_size=16,
                              hovertemplate="%{label}: %{percent}<extra></extra>",
                              marker=dict(line=dict(color="white", width=2)))
            fig.update_layout(legend=dict(orientation="h", y=-0.1))
            st.plotly_chart(style(fig), width="stretch")
            explain(f"half of all the empty space sits in just {n_half} buildings out of {n:,}. "
                    "GSA can focus on a short list instead of every building.")

        with c2:
            top15 = ranked.head(15).iloc[::-1].copy()
            fig = lollipop(top15, available, "Real Property Asset Name",
                           "The 15 buildings with the most empty space", "Empty space (sq ft)",
                           labels=[f"{millions(v)} ({c})" for v, c in zip(top15[available], top15["City"].str.title())])
            st.plotly_chart(style(fig, height=520), width="stretch")
            explain("these buildings are GSA's priority list: reviewing them first gives "
                    "the biggest saving for the least effort.")

#tab 4 answers the fourth question how many buildings are mostly empty
with tab4:
    st.header("Q4. How many buildings are mostly empty?")
    c1, c2 = st.columns(2)

    with c1:
        counts = f["status"].value_counts().reindex(STATUS).fillna(0).reset_index()
        counts.columns = ["Status", "Buildings"]
        pct_me = len(mostly_empty) / len(f) * 100
        fig = px.pie(
            counts, names="Status", values="Buildings", hole=0.55,
            color="Status", color_discrete_map=STATUS_COLOURS, category_orders={"Status": STATUS},
            title=f"{len(mostly_empty):,} of {len(f):,} buildings ({pct_me:.0f}%) are mostly empty",
        )
        fig.update_traces(sort=False, textinfo="value+percent", textfont_size=15,
                          hovertemplate="%{label}: %{value} buildings<extra></extra>",
                          marker=dict(line=dict(color="white", width=2)))
        fig.update_layout(legend=dict(orientation="h", y=-0.1))
        st.plotly_chart(style(fig), width="stretch")
        me_share = mostly_empty[available].sum() / f[available].sum() * 100 if f[available].sum() > 0 else 0
        explain(f"these {len(mostly_empty):,} mostly empty buildings hold {me_share:.0f}% of all "
                "empty space. They are the strongest candidates to sell, combine or fill.")

    with c2:
        by_reg = f.groupby(["Region", "status"]).size().reset_index(name="Buildings")
        me_reg = by_reg[by_reg["status"] == STATUS[2]].sort_values("Buildings")
        order = me_reg["Region"].tolist() + [r for r in by_reg["Region"].unique() if r not in me_reg["Region"].tolist()]
        title = "Number of buildings in each region, by how empty they are"
        if not me_reg.empty:
            worst = me_reg.iloc[-1]
            title = f"{worst['Region']} has the most mostly-empty buildings ({worst['Buildings']})"
        fig = px.bar(
            by_reg, y="Region", x="Buildings", color="status", orientation="h",
            category_orders={"Region": order[::-1], "status": STATUS},
            color_discrete_map=STATUS_COLOURS, title=title,
            labels={"status": ""},
        )
        fig.update_traces(hovertemplate="%{y}: %{x} buildings<extra></extra>")
        fig.update_layout(barmode="stack", legend=dict(orientation="h", y=-0.15))
        st.plotly_chart(style(fig, height=460), width="stretch")
        explain("the dark blue part of each bar is the mostly empty buildings in that region.")

    st.subheader("List of mostly empty buildings")
    me_list = mostly_empty.sort_values(available, ascending=False)[
        ["Real Property Asset Name", "City", "State", "Region", area, available, "vacancy_rate"]
    ].rename(columns={area: "Total sq ft", available: "Empty sq ft", "vacancy_rate": "Share empty"})
    st.dataframe(me_list, hide_index=True, width="stretch",
                 column_config={"Share empty": st.column_config.NumberColumn(format="percent"),
                                "Total sq ft": st.column_config.NumberColumn(format="localized"),
                                "Empty sq ft": st.column_config.NumberColumn(format="localized")})
    st.download_button("Download this list (CSV)", me_list.to_csv(index=False),
                       file_name="gsa_mostly_empty_buildings.csv", mime="text/csv")

#sensitivity analysis and descision log
with tab5:
    st.header("Do the findings still hold if the data decisions change?")
    st.markdown("Each line recalculates Question 2 (empty space by building age) with a different "
                "data-cleaning decision. **If all lines go down from left to right, the finding is reliable.**")

    base = owned.copy()
    if sel_regions:
        base = base[base["GSA Region"].isin(sel_regions)]
    if sel_states:
        base = base[base["State"].isin(sel_states)]

    scenarios = {
        "A. All cleaned data": base,
        "B. Without very large buildings": base[~base["large_building_outlier"]],
        "C. Without the 62 corrected rows": base[~base["available_exceeds_rentable"]],
    }
    rows, lines = [], []
    for name, data in scenarios.items():
        reg = vacancy_by(data, "Region")
        rows.append({
            "Scenario": name,
            "Buildings": len(data),
            "Share of space empty (%)": round(vacancy_per(data), 1),
            "Emptiest region (Q1)": reg.loc[reg["empty_per"].idxmax(), "Region"] if not reg.empty else "-",
            "Mostly empty buildings (Q4)": int((data["status"] == STATUS[2]).sum()),
        })
        a = vacancy_by(data[data["age_band"].isin(AGE_ORDER)], "age_band")
        a["When built"] = a["age_band"].map(AGE_LABELS)
        a["Scenario"] = name
        lines.append(a)

    lines = pd.concat(lines)
    lines["When built"] = pd.Categorical(lines["When built"], [AGE_LABELS[a] for a in AGE_ORDER], ordered=True)
    lines = lines.sort_values(["Scenario", "When built"])
    fig = px.line(
        lines, x="When built", y="empty_per", color="Scenario", markers=True,
        category_orders={"When built": [AGE_LABELS[a] for a in AGE_ORDER]},
        title="Share of space empty by building age, under each scenario",
        labels={"empty_per": "Share of space that is empty (%)"},
        color_discrete_sequence=[BLUE, ORANGE, "#00b894"],
    )
    fig.update_traces(line_width=3, marker_size=10)
    st.plotly_chart(style(fig), width="stretch")
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("If a value in the table changes between scenarios, that finding depends on a data decision and should be reported with care.")

    with st.expander("Analytical decision log"):
        st.markdown(
            """
| # | What I found | What I changed | Why |
|---|---|---|---|
| 1 | All 414 leased buildings have no construction date; 402 have no available space | Left them empty and analysed owned buildings only | The gaps are structural, so filling them would invent data |
| 2 | One construction date of 2029 | Set it to empty and flagged it | A future date is impossible |
| 3 | 3 negative areas; 62 buildings with more available than total space | Set negative areas to 0; capped available at total | Area can't be negative and a building can't be more than 100% empty |
| 4 | 261 zero-area assets (car parks, sheds) | Left out of the dashboard | They have no rentable space |
| 5 | 278 very large buildings (IQR outliers) | Kept and flagged; added a filter to leave them out | Real buildings, not errors |

"""
        )

    with st.expander("Data notes and limitations"):
        st.markdown(
            """
- Source: GSA Inventory of Owned and Leased Properties (data.gov), cleaned in the jupyter notebook.
- Only **owned** buildings with rentable space are shown, because empty space is not recorded for leased buildings.
- The map shows US states only; territories are not drawn.
- The data shows *where* space is empty, not *why*. Causes such as building condition orocal demand would need other data to confirm.
"""
        )
