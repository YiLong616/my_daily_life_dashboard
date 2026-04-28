import streamlit as st
from supabase import create_client, Client
import pandas as pd
import plotly.express as px

# ==========================================
# 0. 頁面基礎設定
# ==========================================
st.set_page_config(page_title="個人動態儀表板", page_icon="📊", layout="wide")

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

@st.cache_data(ttl=300) # 快取 5 分鐘
def load_data():
    """抓取並清理 Supabase 資料"""
    # 抓取 daily_records 所有資料並依時間遞減排序
    response = supabase.table("daily_records").select("*").order("created_at", desc=True).execute()
    
    # 如果完全沒有資料，回傳空的 DataFrame
    if not response.data:
        return pd.DataFrame()
        
    df = pd.DataFrame(response.data)
    
    # 資料清理與時間轉換 (處理潛在的空值錯誤)
    if not df.empty and 'created_at' in df.columns:
        # 將 UTC 時間轉為台灣時間 (GMT+8)
        df['created_at'] = pd.to_datetime(df['created_at']).dt.tz_convert('Asia/Taipei')
        # 建立純日期欄位，方便後續做日曆分析
        df['date'] = df['created_at'].dt.date
        # 確保 category 和 tags 欄位沒有 NaN
        df['category'] = df['category'].fillna("未分類")
        
    return df

# ==========================================
# 2. 畫面佈局與視覺化邏輯
# ==========================================
st.title("📊 個人生活與學習動態儀表板")
st.markdown("透過 Discord 自動化紀錄的個人數據中心")

# 載入資料
df = load_data()

# 檢查是否有資料
if df.empty:
    st.warning("⚠️ 目前資料庫中沒有任何紀錄。請先至 Discord 傳送幾則訊息來啟動系統！")
else:
    # --- 頂部數據總覽 (Metrics) ---
    st.subheader("📌 數據總覽")
    col1, col2, col3 = st.columns(3)
    
    with col1:
        st.metric(label="總紀錄筆數", value=f"{len(df)} 筆")
    with col2:
        top_category = df['category'].value_counts().idxmax()
        st.metric(label="最常出沒頻道", value=top_category)
    with col3:
        latest_record = df['created_at'].max().strftime("%Y/%m/%d %H:%M")
        st.metric(label="最後更新時間", value=latest_record)

    st.divider()

    # --- 圖表區 (Plotly) ---
    st.subheader("📈 頻道紀錄分佈")
    
    # 計算各分類的數量並繪圖
    cat_counts = df['category'].value_counts().reset_index()
    cat_counts.columns = ['category', 'count']
    
    fig = px.bar(
        cat_counts, 
        x='category', 
        y='count', 
        color='category', 
        text_auto=True,
        labels={'category': '頻道分類', 'count': '紀錄筆數'},
        template="plotly_white"
    )
    # 隱藏圖例以保持版面簡潔
    fig.update_layout(showlegend=False) 
    st.plotly_chart(fig, use_container_width=True)

    st.divider()

    # --- 標籤熱度分析區 ---
    st.subheader("🏷️ 標籤熱度排行")
    
    # 1. 排除沒有標籤的紀錄，並將 tags 陣列攤平 (explode)
    tags_df = df.dropna(subset=['tags']).explode('tags')
    
    if not tags_df.empty:
        # 2. 計算每個標籤的出現次數，取前 10 名
        tags_count = tags_df['tags'].value_counts().reset_index().head(10)
        tags_count.columns = ['標籤', '次數']
        
        # 3. 畫出橫向長條圖 (適合文字較長的標籤)
        fig_tags = px.bar(
            tags_count, 
            x='次數', 
            y='標籤', 
            orientation='h', # 橫向顯示
            color='次數',
            color_continuous_scale='Blues', # 套用漸層藍色
            text_auto=True
        )
        # 讓排名第一的在最上面
        fig_tags.update_layout(yaxis={'categoryorder':'total ascending'})
        st.plotly_chart(fig_tags, use_container_width=True)
    else:
        st.info("目前還沒有使用過 #標籤 喔！")

    st.divider()

    # --- 每日活動趨勢區 ---
    st.subheader("📅 每日紀錄趨勢")
    
    # 1. 以日期 (date) 為單位進行群組統計
    daily_count = df.groupby('date').size().reset_index(name='紀錄筆數')
    
    # 2. 畫出時間序列摺線圖
    fig_trend = px.line(
        daily_count, 
        x='date', 
        y='紀錄筆數', 
        markers=True, # 顯示資料點
        labels={'date': '日期'}
    )
    # 讓 X 軸顯示得更乾淨，並補滿日期的空缺
    fig_trend.update_xaxes(type='category') 
    st.plotly_chart(fig_trend, use_container_width=True)

    st.divider()

    # --- 原始資料檢視區 ---
    st.subheader("📝 歷史紀錄回顧")
    
    # 建立側邊欄過濾器
    st.sidebar.header("篩選條件")
    
    # 1. 新增文字搜尋框
    search_term = st.sidebar.text_input("🔍 關鍵字搜尋：", placeholder="例如：羽球、靈感...")
    
    # 2. 頻道多選器
    selected_category = st.sidebar.multiselect(
        "選擇要檢視的頻道：", 
        options=df['category'].unique(),
        default=df['category'].unique()
    )
    
    # --- 執行資料過濾 ---
    # 先依頻道過濾
    filtered_df = df[df['category'].isin(selected_category)].copy()
    
    # 再依關鍵字過濾 (如果使用者有輸入文字)
    if search_term and not filtered_df.empty:
        # 將 tags 陣列轉成文字，方便一起搜尋
        filtered_df['tags_str'] = filtered_df['tags'].apply(lambda x: " ".join(x) if isinstance(x, list) else "")
        
        # 核心搜尋邏輯：內文包含關鍵字 OR 標籤包含關鍵字 (忽略大小寫)
        mask = (
            filtered_df['content'].str.contains(search_term, case=False, na=False) | 
            filtered_df['tags_str'].str.contains(search_term, case=False, na=False)
        )
        filtered_df = filtered_df[mask]

    # --- 顯示結果 ---
    if filtered_df.empty:
        st.info("找不到符合條件的紀錄，換個關鍵字試試看吧！")
    else:
        # 將時間格式化得比較好閱讀
        filtered_df['created_at'] = filtered_df['created_at'].dt.strftime('%Y-%m-%d %H:%M')
        
        display_df = filtered_df[['created_at', 'category', 'tags', 'content']]
        
        # 顯示互動式表格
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