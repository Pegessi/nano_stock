import streamlit as st
import pandas as pd
import sqlite3
import datetime
import plotly.express as px
import plotly.graph_objects as go

# --- 配置与初始化 ---
st.set_page_config(
    page_title="My Wealth Plan | 个人资产管家",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 初始化数据库
def init_db():
    conn = sqlite3.connect('finance_data.db')
    c = conn.cursor()
    # 交易记录表
    c.execute('''CREATE TABLE IF NOT EXISTS transactions
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  date TEXT,
                  type TEXT,
                  category TEXT,
                  amount REAL,
                  note TEXT)''')
    # 资产快照表 (用于记录每日/每月净值)
    c.execute('''CREATE TABLE IF NOT EXISTS asset_snapshot
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  date TEXT,
                  total_assets REAL,
                  total_liabilities REAL)''')
    # 资产分布配置表
    c.execute('''CREATE TABLE IF NOT EXISTS asset_allocation
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  label TEXT UNIQUE,
                  percentage REAL)''')
    # 初始化默认资产分布（如果表为空）
    c.execute("SELECT COUNT(*) FROM asset_allocation")
    if c.fetchone()[0] == 0:
        default_allocations = [
            ('美股 ETF (QQQ/VOO)', 40),
            ('中国核心资产 (300/恒生)', 30),
            ('黄金/大宗', 10),
            ('债券/备用金', 20)
        ]
        c.executemany("INSERT INTO asset_allocation (label, percentage) VALUES (?, ?)", default_allocations)
    conn.commit()
    conn.close()

init_db()

# --- 数据操作函数 ---
def add_transaction(date, type_, category, amount, note):
    conn = sqlite3.connect('finance_data.db')
    c = conn.cursor()
    c.execute("INSERT INTO transactions (date, type, category, amount, note) VALUES (?, ?, ?, ?, ?)",
              (date, type_, category, amount, note))
    conn.commit()
    conn.close()

def get_transactions():
    conn = sqlite3.connect('finance_data.db')
    df = pd.read_sql_query("SELECT * FROM transactions ORDER BY date DESC", conn)
    conn.close()
    return df

def get_summary():
    df = get_transactions()
    if df.empty:
        return 0, 0, 0
    
    # 简单逻辑：收入 - 支出 = 结余 (这里简化处理，实际可视需求调整)
    income = df[df['type'] == '收入']['amount'].sum()
    expense = df[df['type'] == '支出']['amount'].sum()
    # 投资金额通常视为一种"支出"流向资产账户，但在净值计算中需单独处理
    # 这里我们简单计算：当前净资产 = 初始本金(假设) + 收入 - 支出
    # 为了更准确，建议用户直接录入"资产快照"
    return income, expense, income - expense

def get_asset_allocation():
    """获取资产分布配置"""
    conn = sqlite3.connect('finance_data.db')
    df = pd.read_sql_query("SELECT * FROM asset_allocation ORDER BY id", conn)
    conn.close()
    return df

def save_asset_allocation(allocations):
    """保存资产分布配置
    allocations: list of tuples [(label, percentage), ...]
    """
    conn = sqlite3.connect('finance_data.db')
    c = conn.cursor()
    # 清空现有数据
    c.execute("DELETE FROM asset_allocation")
    # 插入新数据
    c.executemany("INSERT INTO asset_allocation (label, percentage) VALUES (?, ?)", allocations)
    conn.commit()
    conn.close()

# --- 侧边栏：数据录入 ---
with st.sidebar:
    st.header("📝 记一笔")
    
    with st.expander("新增收支/投资", expanded=True):
        date = st.date_input("日期", datetime.date.today())
        trans_type = st.selectbox("类型", ["收入", "支出", "投资投入", "投资赎回"])
        
        if trans_type == "收入":
            category = st.selectbox("类别", ["工资", "奖金", "理财收益", "其他"])
        elif trans_type == "支出":
            category = st.selectbox("类别", ["餐饮", "房租/房贷", "交通", "购物", "其他"])
        elif "投资" in trans_type:
            category = st.selectbox("标的", ["股票ETF", "黄金", "债券/理财", "备用金"])
            
        amount = st.number_input("金额 (¥)", min_value=0.0, step=100.0)
        note = st.text_input("备注", placeholder="例如：11月工资定投")
        
        if st.button("提交记录", type="primary"):
            add_transaction(date, trans_type, category, amount, note)
            st.success("记录已保存！")
            st.rerun()

    st.markdown("---")
    st.header("📈 净值更新")
    with st.expander("录入当前总资产"):
        snapshot_date = st.date_input("记录日期", datetime.date.today(), key="snap_date")
        current_asset = st.number_input("当前总资产 (¥)", min_value=0.0, step=1000.0)
        current_liabilities = st.number_input("当前总负债 (¥)", min_value=0.0, step=1000.0)
        if st.button("更新净值"):
            conn = sqlite3.connect('finance_data.db')
            c = conn.cursor()
            c.execute("INSERT INTO asset_snapshot (date, total_assets, total_liabilities) VALUES (?, ?, ?)",
                      (snapshot_date, current_asset, current_liabilities))
            conn.commit()
            conn.close()
            st.success("净值已更新！")
            st.rerun()
    
    st.markdown("---")
    st.header("⚙️ 资产配置")
    with st.expander("设置投资资产分布", expanded=False):
        allocation_df = get_asset_allocation()
        
        # 初始化 session_state
        if 'editing_allocations' not in st.session_state:
            if not allocation_df.empty:
                st.session_state.editing_allocations = [
                    (row['label'], float(row['percentage'])) 
                    for _, row in allocation_df.iterrows()
                ]
            else:
                st.session_state.editing_allocations = [("新类别", 0.0)]
        
        allocations = st.session_state.editing_allocations
        
        st.write("**当前配置：**")
        # 创建可编辑的配置界面
        new_allocations = []
        for idx, (label, pct) in enumerate(allocations):
            col1, col2 = st.columns([3, 1])
            with col1:
                new_label = st.text_input("资产类别", value=label, key=f"label_{idx}")
            with col2:
                new_pct = st.number_input("比例 (%)", min_value=0.0, max_value=100.0, 
                                        value=pct, step=1.0, key=f"pct_{idx}")
            new_allocations.append((new_label, new_pct))
        
        # 更新 session_state
        st.session_state.editing_allocations = new_allocations
        
        # 添加新行按钮
        if st.button("➕ 添加新类别"):
            st.session_state.editing_allocations.append(("新类别", 0.0))
            st.rerun()
        
        # 计算总比例
        total_pct = sum(pct for _, pct in new_allocations)
        st.write(f"**总比例：** {total_pct:.1f}%")
        if abs(total_pct - 100.0) > 0.01:
            st.warning(f"⚠️ 总比例应为 100%，当前为 {total_pct:.1f}%")
        
        # 保存按钮
        if st.button("💾 保存配置", type="primary"):
            # 删除空标签的行
            final_allocations = [(label, pct) for label, pct in new_allocations if label.strip()]
            if final_allocations:
                save_asset_allocation(final_allocations)
                st.session_state.editing_allocations = final_allocations
                st.success("配置已保存！")
                st.rerun()
            else:
                st.error("至少需要保留一个有效的资产类别！")
        
        # 删除按钮
        if len(new_allocations) > 1:
            st.write("**删除类别：**")
            delete_idx = st.selectbox("选择要删除的类别", 
                                     range(len(new_allocations)),
                                     format_func=lambda x: new_allocations[x][0],
                                     key="delete_select")
            if st.button("🗑️ 删除选中类别"):
                new_allocations.pop(delete_idx)
                st.session_state.editing_allocations = new_allocations
                st.rerun()
        
        # 重置按钮
        if st.button("🔄 重置为数据库配置"):
            if not allocation_df.empty:
                st.session_state.editing_allocations = [
                    (row['label'], float(row['percentage'])) 
                    for _, row in allocation_df.iterrows()
                ]
                st.rerun()

# --- 主界面 ---
st.title("💰 个人财富指挥中心")
st.markdown(f"**当前策略：** 稳健增长 (目标年化 10-15%) | **月薪分配：** 50% 投资 / 30% 生活 / 20% 储蓄")

# 1. 核心指标卡片
income, expense, balance = get_summary()
col1, col2, col3, col4 = st.columns(4)

# 获取最新净值
conn = sqlite3.connect('finance_data.db')
snap_df = pd.read_sql_query("SELECT * FROM asset_snapshot ORDER BY date DESC LIMIT 1", conn)
conn.close()

net_worth = 0
if not snap_df.empty:
    net_worth = snap_df.iloc[0]['total_assets'] - snap_df.iloc[0]['total_liabilities']

col1.metric("📊 当前净资产", f"¥ {net_worth:,.2f}", delta="实时更新")
col2.metric("📥 总收入 (累计)", f"¥ {income:,.2f}")
col3.metric("📤 总支出 (累计)", f"¥ {expense:,.2f}")
col4.metric("💰 理论结余", f"¥ {balance:,.2f}", help="收入 - 支出 (不含投资浮动)")

st.divider()

# 2. 图表区域
c1, c2 = st.columns([2, 1])

with c1:
    st.subheader("📈 净值增长趋势")
    conn = sqlite3.connect('finance_data.db')
    trend_df = pd.read_sql_query("SELECT * FROM asset_snapshot ORDER BY date", conn)
    conn.close()
    
    if not trend_df.empty:
        trend_df['Net Worth'] = trend_df['total_assets'] - trend_df['total_liabilities']
        fig_trend = px.area(trend_df, x='date', y='Net Worth', 
                            title='个人财富净值走势', markers=True,
                            color_discrete_sequence=['#00CC96'])
        fig_trend.update_layout(xaxis_title="日期", yaxis_title="净值 (元)")
        st.plotly_chart(fig_trend, use_container_width=True)
    else:
        st.info("暂无净值数据，请在侧边栏录入‘净值更新’。")

with c2:
    st.subheader("🍰 投资资产分布")
    # 从数据库获取资产分布配置
    allocation_df = get_asset_allocation()
    
    if not allocation_df.empty:
        labels = allocation_df['label'].tolist()
        percentages = allocation_df['percentage'].tolist()
        
        # 获取当前总资产用于计算实际金额
        conn = sqlite3.connect('finance_data.db')
        snap_df = pd.read_sql_query("SELECT * FROM asset_snapshot ORDER BY date DESC LIMIT 1", conn)
        conn.close()
        
        total_assets = 0
        if not snap_df.empty:
            total_assets = snap_df.iloc[0]['total_assets']
        
        # 计算实际金额
        actual_amounts = [total_assets * pct / 100.0 for pct in percentages]
        
        # 创建饼图
        fig_pie = go.Figure(data=[go.Pie(
            labels=labels, 
            values=percentages, 
            hole=.4,
            textinfo='label+percent',
            hovertemplate='<b>%{label}</b><br>' +
                         '比例: %{percent}<br>' +
                         '金额: ¥%{customdata:,.2f}<extra></extra>',
            customdata=actual_amounts
        )])
        fig_pie.update_layout(title_text="目标仓位配置", showlegend=True)
        st.plotly_chart(fig_pie, use_container_width=True)
        
        # 显示详细数据表格（比例和金额）
        st.write("**详细分布：**")
        display_df = pd.DataFrame({
            '资产类别': labels,
            '目标比例 (%)': percentages,
            '对应金额 (¥)': actual_amounts
        })
        st.dataframe(
            display_df,
            column_config={
                "资产类别": "资产类别",
                "目标比例 (%)": st.column_config.NumberColumn("目标比例 (%)", format="%.1f"),
                "对应金额 (¥)": st.column_config.NumberColumn("对应金额 (¥)", format="¥ %,.2f")
            },
            use_container_width=True,
            hide_index=True
        )
        
        if total_assets == 0:
            st.info("💡 提示：请在侧边栏录入总资产后，将显示对应的实际金额。")
    else:
        st.info("暂无资产分布配置，请在侧边栏设置。")

# 3. 详细记录报表
st.divider()
st.subheader("📋 收支与投资流水")

df_trans = get_transactions()
if not df_trans.empty:
    # 简单的筛选器
    filter_type = st.multiselect("筛选类型", df_trans['type'].unique(), default=df_trans['type'].unique())
    filtered_df = df_trans[df_trans['type'].isin(filter_type)]
    
    st.dataframe(
        filtered_df,
        column_config={
            "date": "日期",
            "type": "类型",
            "category": "类别",
            "amount": st.column_config.NumberColumn("金额", format="¥ %.2f"),
            "note": "备注"
        },
        use_container_width=True,
        hide_index=True
    )
else:
    st.write("暂无记录，请在左侧添加。")

# --- 底部提示 ---
st.markdown("---")
st.caption("🔒 数据存储在本地 `finance_data.db`，由 Streamlit 驱动。支持深色模式（根据系统设置自动切换）。")