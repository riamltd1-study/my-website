import streamlit as st
import sqlite3
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime

# 페이지 설정
st.set_page_config(layout="wide", page_title="Chinook Analytics", page_icon="🎵")

# CSS 커스텀 (폰트 및 스타일)
st.markdown("""
    <style>
    .main { background-color: #f8fafc; }
    .stMetric { background-color: #ffffff; padding: 15px; border-radius: 10px; box-shadow: 0 2px 4px rgba(0,0,0,0.05); }
    </style>
    """, unsafe_allow_html=True)

# DB 연결 함수
def get_connection():
    return sqlite3.connect('chinook.db')

@st.cache_data
def load_data(query):
    conn = get_connection()
    df = pd.read_sql(query, conn)
    conn.close()
    return df

# 데이터 로딩 스피너
with st.spinner('데이터를 분석 중입니다...'):
    # 기본 매출 데이터 로드
    raw_sales = load_data("""
        SELECT i.InvoiceId, i.CustomerId, i.InvoiceDate, i.Total, i.BillingCountry,
               c.FirstName || ' ' || c.LastName as CustomerName,
               e.FirstName || ' ' || e.LastName as SupportRep
        FROM invoices i
        JOIN customers c ON i.CustomerId = c.CustomerId
        JOIN employees e ON c.SupportRepId = e.EmployeeId
    """)
    raw_sales['InvoiceDate'] = pd.to_datetime(raw_sales['InvoiceDate'])
    raw_sales['Year'] = raw_sales['InvoiceDate'].dt.year
    raw_sales['Month'] = raw_sales['InvoiceDate'].dt.month
    raw_sales['MonthYear'] = raw_sales['InvoiceDate'].dt.to_period('M').astype(str)

# 사이드바 설정
st.sidebar.title("🎵 Chinook Dashboard")
page = st.sidebar.radio("분석 페이지 선택", ["매출 Overview", "고객 & 지역 분석", "장르 & 상품 분석", "영업사원 성과"])

# 공통 필터
st.sidebar.markdown("---")
st.sidebar.subheader("Global Filters")
years = sorted(raw_sales['Year'].unique())
year_range = st.sidebar.slider("연도 선택", min(years), max(years), (min(years), max(years)))
countries = sorted(raw_sales['BillingCountry'].unique())
selected_countries = st.sidebar.multiselect("국가 선택", countries, default=countries)

# 데이터 필터링 적용
df_filtered = raw_sales[
    (raw_sales['Year'] >= year_range[0]) & 
    (raw_sales['Year'] <= year_range[1]) & 
    (raw_sales['BillingCountry'].isin(selected_countries))
]

# --- 페이지 1: 매출 Overview ---
if page == "매출 Overview":
    st.title("📈 매출 Overview")
    
    # KPI 계산
    total_rev = df_filtered['Total'].sum()
    total_orders = df_filtered['InvoiceId'].nunique()
    total_cust = df_filtered['CustomerId'].nunique()
    avg_order = total_rev / total_orders if total_orders > 0 else 0

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("총 매출", f"${total_rev:,.2f}")
    col2.metric("총 주문수", f"{total_orders:,}")
    col3.metric("고객 수", f"{total_cust:,}")
    col4.metric("평균 주문액", f"${avg_order:,.2f}")

    st.markdown("---")
    
    c1, c2 = st.columns([2, 1])
    
    with c1:
        st.subheader("연도별 매출 추이")
        yearly_sales = df_filtered.groupby('Year')['Total'].sum().reset_index()
        fig_line = px.line(yearly_sales, x='Year', y='Total', markers=True, 
                           line_shape='spline', color_discrete_sequence=['#38bdf8'])
        st.plotly_chart(fig_line, use_container_width=True)

    with c2:
        st.subheader("월별 매출 히트맵")
        heatmap_data = df_filtered.pivot_table(index='Year', columns='Month', values='Total', aggfunc='sum').fillna(0)
        fig_heat = px.imshow(heatmap_data, labels=dict(x="Month", y="Year", color="Revenue"),
                             color_continuous_scale='Viridis')
        st.plotly_chart(fig_heat, use_container_width=True)

# --- 페이지 2: 고객 & 지역 분석 ---
elif page == "고객 & 지역 분석":
    st.title("🌍 고객 & 지역 분석")
    
    c1, c2 = st.columns(2)
    
    with c1:
        st.subheader("국가별 매출 Top 10")
        country_sales = df_filtered.groupby('BillingCountry')['Total'].sum().nlargest(10).reset_index()
        fig_bar = px.bar(country_sales, x='Total', y='BillingCountry', orientation='h', color='Total')
        st.plotly_chart(fig_bar, use_container_width=True)

    with c2:
        st.subheader("고객수 vs 평균 주문액")
        bubble_data = df_filtered.groupby('BillingCountry').agg({'CustomerId': 'nunique', 'Total': 'mean'}).reset_index()
        fig_scatter = px.scatter(bubble_data, x='CustomerId', y='Total', size='Total', hover_name='BillingCountry', 
                                 color='BillingCountry', labels={'CustomerId': '고객 수', 'Total': '평균 매출'})
        st.plotly_chart(fig_scatter, use_container_width=True)

    st.subheader("고객별 총 구매액 순위")
    cust_rank = df_filtered.groupby('CustomerName').agg({'Total': 'sum', 'InvoiceId': 'count'}).rename(columns={'Total':'총구매액', 'InvoiceId':'주문횟수'}).sort_values(by='총구매액', ascending=False)
    st.dataframe(cust_rank, use_container_width=True)

# --- 페이지 3: 장르 & 상품 분석 ---
elif page == "장르 & 상품 분석":
    st.title("🎵 장르 & 상품 분석")
    
    # 장르 데이터 로드
    genre_data = load_data(f"""
        SELECT g.Name as Genre, i.Total, i.InvoiceDate, ar.Name as Artist
        FROM invoice_items ii
        JOIN tracks t ON ii.TrackId = t.TrackId
        JOIN genres g ON t.GenreId = g.GenreId
        JOIN invoices i ON ii.InvoiceId = i.InvoiceId
        JOIN albums al ON t.AlbumId = al.AlbumId
        JOIN artists ar ON al.ArtistId = ar.ArtistId
        WHERE i.BillingCountry IN ({','.join(['?']*len(selected_countries))})
    """, params=selected_countries) # 실제 배포 시에는 SQL 인젝션 방지 처리가 필요하지만 여기선 간략화
    
    genre_data['Year'] = pd.to_datetime(genre_data['InvoiceDate']).dt.year
    genre_filtered = genre_data[(genre_data['Year'] >= year_range[0]) & (genre_data['Year'] <= year_range[1])]

    c1, c2 = st.columns(2)
    
    with c1:
        st.subheader("장르별 판매 비중")
        fig_pie = px.pie(genre_filtered, names='Genre', values='Total', hole=0.4)
        st.plotly_chart(fig_pie, use_container_width=True)
        
    with c2:
        st.subheader("인기 아티스트 Top 15")
        artist_sales = genre_filtered.groupby('Artist')['Total'].sum().nlargest(15).reset_index()
        fig_art = px.bar(artist_sales, x='Total', y='Artist', orientation='h', color_discrete_sequence=['#fbbf24'])
        st.plotly_chart(fig_art, use_container_width=True)

    st.subheader("장르별 매출 트렌드")
    genre_trend = genre_filtered.groupby(['Year', 'Genre'])['Total'].sum().reset_index()
    fig_area = px.area(genre_trend, x='Year', y='Total', color='Genre')
    st.plotly_chart(fig_area, use_container_width=True)

# --- 페이지 4: 영업사원 성과 ---
elif page == "영업사원 성과":
    st.title("💼 영업사원 성과 분석")
    
    emp_stats = df_filtered.groupby('SupportRep').agg({
        'Total': 'sum',
        'InvoiceId': 'nunique',
        'CustomerId': 'nunique'
    }).reset_index().rename(columns={'Total':'매출액', 'InvoiceId':'주문수', 'CustomerId':'담당고객수'})

    st.subheader("담당자별 주요 지표 비교")
    fig_emp = px.bar(emp_stats, x='SupportRep', y=['매출액', '주문수', '담당고객수'], barmode='group')
    st.plotly_chart(fig_emp, use_container_width=True)

    c1, c2 = st.columns(2)
    
    with c1:
        st.subheader("월별 매출 기여도")
        emp_trend = df_filtered.groupby(['MonthYear', 'SupportRep'])['Total'].sum().reset_index()
        fig_et = px.line(emp_trend, x='MonthYear', y='Total', color='SupportRep', markers=True)
        st.plotly_chart(fig_et, use_container_width=True)
        
    with c2:
        st.subheader("담당자별 고객 국가 분포")
        fig_sun = px.sunburst(df_filtered, path=['SupportRep', 'BillingCountry'], values='Total')
        st.plotly_chart(fig_sun, use_container_width=True)

# 에러 처리 예시
if df_filtered.empty:
    st.warning("선택한 필터 조건에 해당하는 데이터가 없습니다. 필터를 조정해 주세요.")