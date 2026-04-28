import streamlit as st
from supabase import create_client, Client
import pandas as pd
import plotly.express as px
from datetime import datetime

# ==========================================
# 0. 頁面基礎設定
# ==========================================
st.set_page_config(
    page_title="個人數位記錄 | 生活與學習分析",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 隱藏預設的 Streamlit 樣式以提升美觀
st.markdown("""
    <style>
    .stMetric { background-color: #ffffff; padding: 15px; border-radius: 10px; box-shadow: 0 2px 4px rgba(0,0,0,0.05); }
    </style>
    """, unsafe_allow_html=True)

# ==========================================
# 1. 資料庫連線與抓取 (快取機制優化)
# ==========================================
@st.cache_resource
def init_connection() -> Client:
    """初始化 Supabase 連線，使用 secrets 管理金鑰"""
    try:
        url = st.secrets["SUPABASE_URL"]
        key = st.secrets["SUPABASE_KEY"]
        return create_client(url, key)
    except Exception as e:
        st.error(f"資料庫連線失敗，請檢查 .streamlit/secrets.toml 設定: {e}")
        st.stop()

supabase = init_connection()

@st.cache_data(ttl=60) # 快取縮短為 1 分鐘，提升即時性
def load_data():
    """抓取並清理 Supabase 資料"""
    response = supabase.table("daily_records").select("*").order("created_at", desc=True).execute()
    
    if not response.data:
        return pd.DataFrame()
        
    df = pd.DataFrame(response.data)
    
    if not df.empty and 'created_at' in df.columns:
        # 時間轉換與特徵工程
        df['created_at'] = pd.to_datetime(df['created_at']).dt.tz_convert('Asia/Taipei')
        df['date'] = df['created_at'].dt.date
        
        # 萃取「星期」與「小時」供熱點圖使用
        weekday_map = {0: '一', 1: '二', 2: '三', 3: '四', 4: '五', 5: '六', 6: '日'}
        df['weekday_num'] = df['created_at'].dt.dayofweek
        df['weekday'] = df['weekday_num'].map(weekday_map)
        df['hour'] = df['created_at'].dt.hour
        
        df['category'] = df['category'].fillna("未分類")
        df['content'] = df['content'].fillna("")
        
    return df

# ==========================================
# 2. 側邊欄：進階過濾系統
# ==========================================
st.sidebar.title("篩選與檢索")
df_raw = load_data()

if not df_raw.empty:
    # A. 關鍵字搜尋
    search_term = st.sidebar.text_input("關鍵字搜尋", placeholder="例如：羽球、靈感...")

    # B. 頻道多選器
    all_categories = sorted(df_raw['category'].unique())
    selected_category = st.sidebar.multiselect("頻道分類", options=all_categories, default=all_categories)

    # C. 日期範圍篩選
    min_date = df_raw['date'].min()
    max_date = df_raw['date'].max()
    date_range = st.sidebar.date_input("日期範圍", [min_date, max_date])

    # --- 執行資料過濾 ---
    mask = df_raw['category'].isin(selected_category)
    
    if search_term:
        df_raw['tags_str'] = df_raw['tags'].apply(lambda x: " ".join(x) if isinstance(x, list) else "")
        mask &= (df_raw['content'].str.contains(search_term, case=False, na=False) | 
                 df_raw['tags_str'].str.contains(search_term, case=False, na=False))
                 
    if len(date_range) == 2:
        mask &= (df_raw['date'] >= date_range[0]) & (df_raw['date'] <= date_range[1])
        
    df = df_raw[mask]
else:
    df = df_raw

# ==========================================
# 3. 主畫面佈局
# ==========================================
st.title("個人數位記錄 | 生活與學習分析")
st.caption(f"數據最後更新時間：{pd.Timestamp.now('Asia/Taipei').strftime('%Y-%m-%d %H:%M:%S')}")

if df_raw.empty:
    st.warning("目前資料庫中沒有任何紀錄。請先至 Discord 傳送幾則訊息來啟動系統！")
else:
    # --- 頂部數據總覽 (Metrics) ---
    m_col1, m_col2, m_col3, m_col4 = st.columns(4)
    with m_col1:
        st.metric(label="總紀錄筆數", value=f"{len(df)} 筆")
    with m_col2:
        st.metric(label="活躍天數", value=f"{df['date'].nunique()} 天")
    with m_col3:
        top_category = df['category'].value_counts().idxmax() if not df.empty else "無"
        st.metric(label="最常出沒頻道", value=top_category)
    with m_col4:
        # 先把標籤攤平，並「剔除空值」
        valid_tags = df.explode('tags')['tags'].dropna()
        # 確保過濾完空值後，真的還有標籤存在，再抓取第一名
        if not valid_tags.empty:
            top_tag = valid_tags.mode().iloc[0]
        else:
            top_tag = "無"   
        st.metric(label="🏷️ 最常使用標籤", value=top_tag)

    st.divider()

    # --- 視覺化圖表區 (使用 Tabs 分頁保持畫面整潔) ---
    tab1, tab2, tab3 = st.tabs(["分佈與趨勢", "24小時熱點", "標籤排行"])

    with tab1:
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("頻道紀錄分佈")
            cat_counts = df['category'].value_counts().reset_index()
            cat_counts.columns = ['category', 'count']
            fig_bar = px.bar(cat_counts, x='category', y='count', color='category', 
                             text_auto=True, template="plotly_white")
            fig_bar.update_layout(showlegend=False, xaxis_title="頻道分類", yaxis_title="紀錄筆數")
            st.plotly_chart(fig_bar, use_container_width=True)
            
        with c2:
            st.subheader("每日紀錄趨勢")
            daily_count = df.groupby('date').size().reset_index(name='count')
            fig_trend = px.line(daily_count, x='date', y='count', markers=True, template="plotly_white")
            fig_trend.update_layout(xaxis_title="日期", yaxis_title="紀錄筆數")
            fig_trend.update_xaxes(type='category') 
            st.plotly_chart(fig_trend, use_container_width=True)

    with tab2:
        st.subheader("活動時段分佈 (Punch Card)")
        # 計算 星期幾 vs 小時 的紀錄次數
        heatmap_data = df.groupby(['weekday_num', 'weekday', 'hour']).size().reset_index(name='count')
        
        # 繪製密度熱力圖
        fig_heat = px.density_heatmap(
            heatmap_data, 
            x="hour", 
            y="weekday", 
            z="count",
            color_continuous_scale="Teal",
            labels={'hour': '時間 (24小時制)', 'weekday': '星期', 'count': '筆數'}
        )
        # 強制 Y 軸照星期一到日排序，X 軸顯示 0-23
        fig_heat.update_layout(
            yaxis={'categoryarray': ['一', '二', '三', '四', '五', '六', '日']},
            xaxis={'tickmode': 'linear', 'tick0': 0, 'dtick': 1, 'range': [-0.5, 23.5]}
        )
        st.plotly_chart(fig_heat, use_container_width=True)

    with tab3:
        st.subheader("標籤熱度排行 (Top 10)")
        tags_df = df.dropna(subset=['tags']).explode('tags')
        if not tags_df.empty:
            tags_count = tags_df['tags'].value_counts().reset_index().head(10)
            tags_count.columns = ['標籤', '次數']
            fig_tags = px.bar(tags_count, x='次數', y='標籤', orientation='h', 
                              color='次數', color_continuous_scale='Blues', text_auto=True)
            fig_tags.update_layout(yaxis={'categoryorder':'total ascending'}, xaxis_title="出現次數", yaxis_title="")
            st.plotly_chart(fig_tags, use_container_width=True)
        else:
            st.info("目前過濾條件下沒有標籤數據。")

    st.divider()

    # --- 原始資料檢視區 ---
    st.subheader("歷史紀錄回顧")
    
    if df.empty:
        st.info("找不到符合條件的紀錄，換個關鍵字或日期範圍試試看吧！")
    else:
        display_df = df[['created_at', 'category', 'tags', 'content']].copy()
        display_df['created_at'] = display_df['created_at'].dt.strftime('%Y-%m-%d %H:%M')
        
        st.dataframe(
            display_df, 
            column_config={
                "created_at": st.column_config.TextColumn("時間"),
                "category": st.column_config.TextColumn("頻道分類"),
                "tags": st.column_config.ListColumn("標籤"),
                "content": st.column_config.TextColumn("紀錄內容", width="large")
            },
            use_container_width=True,
            hide_index=True
        )
        
        # 匯出 CSV 按鈕
        csv_data = display_df.to_csv(index=False).encode('utf-8-sig')
        st.download_button(
            label="匯出當前篩選數據為 CSV", 
            data=csv_data, 
            file_name="my_digital_brain_records.csv", 
            mime="text/csv"
        )
