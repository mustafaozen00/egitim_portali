import streamlit as st
import os
import sqlite3
import pandas as pd
from datetime import datetime, timedelta


# Streamlit Konfigürasyonu - Dark Mode Uyumlu
st.set_page_config(
    page_title="Kişisel Eğitim SCADA'sı",
    layout="wide",
    initial_sidebar_state="expanded"
)
st.markdown("""
    <style>
        /* Dark mode enhancements - optional, for Streamlit's native dark theme support */
        .stDataFrame {background-color: #222;}
        .metric-label, .metric-value { color: #eee !important;}
    </style>
""", unsafe_allow_html=True)

# Veritabanı bağlantı yardımcı fonksiyonu
def get_connection():
    # app.py'ın olduğu klasörü temel al
    base_dir = os.path.dirname(os.path.abspath(__file__))
    # Veritabanı da aynı klasörde olmalı
    db_path = os.path.join(base_dir, 'egitim_portali.db')
    return sqlite3.connect(db_path, check_same_thread=False)

def fetch_dataframe(query, params=None):
    conn = get_connection()
    df = pd.read_sql_query(query, conn, params=params)
    conn.close()
    return df

def execute_query(query, params=None):
    conn = get_connection()
    cur = conn.cursor()
    if params is None:
        cur.execute(query)
    else:
        cur.execute(query, params)
    conn.commit()
    conn.close()

# --- SIDEBAR ---
st.sidebar.title("Menü")
tab_secenekleri = ["Pano (Dashboard)", "Yeni Veri Girişi", "Veritabanı İzleme"]
sekme = st.sidebar.radio("Bir sekme seçin:", tab_secenekleri, index=0)

# --- PANODA KULLANILACAK ORTAK DEĞİŞKENLER ---
today = datetime.now().date()
today_str = today.strftime('%Y-%m-%d')
yedi_gun_once = (today - timedelta(days=6)).strftime('%Y-%m-%d')  # son 7 güne dahil etmek için

if sekme == "Pano (Dashboard)":
    st.title("📊 Kişisel Eğitim SCADA'sı - Dashboard")

    col1, col2 = st.columns(2)

    # Toplam ezberlenen kelime sayısı (dogru_bilme_sayisi > 0 olanlar ezberlenmiş kabul)
    kelime_sayisi = fetch_dataframe("SELECT COUNT(*) as count FROM kelimeler")['count'][0]
    ders_notu_sayisi = fetch_dataframe("SELECT COUNT(*) as count FROM ders_notlari")['count'][0]

    with col1:
        st.metric("Toplam Kelime", kelime_sayisi)
    with col2:
        st.metric("Toplam Ders Notu", ders_notu_sayisi)

    st.markdown("---")

    # Son 7 günün kelime öğrenme trendi
    kelime_trend = fetch_dataframe("""
        SELECT eklenme_tarihi, COUNT(*) as kelime_sayisi
        FROM kelimeler
        WHERE eklenme_tarihi BETWEEN ? AND ?
        GROUP BY eklenme_tarihi
        ORDER BY eklenme_tarihi
    """, (yedi_gun_once, today_str))

    all_days = pd.date_range(yedi_gun_once, today_str)
    trend_df = pd.DataFrame({'eklenme_tarihi': all_days.date})

    # HATA ÇÖZÜMÜ: Eğer veritabanı boşsa manuel olarak sıfırlarla doldur
    if kelime_trend.empty:
        trend_df['kelime_sayisi'] = 0
        trend_df = trend_df.set_index('eklenme_tarihi')
    else:
        kelime_trend['eklenme_tarihi'] = pd.to_datetime(kelime_trend['eklenme_tarihi']).dt.date
        trend_df = trend_df.merge(kelime_trend, on='eklenme_tarihi', how='left')
        trend_df['kelime_sayisi'] = trend_df['kelime_sayisi'].fillna(0).astype(int)
        trend_df = trend_df.set_index('eklenme_tarihi')

    st.subheader("Son 7 Günlük Kelime Öğrenme Trendiniz")
    st.line_chart(trend_df['kelime_sayisi'])

    st.markdown("---")

    # Bugün tekrar edilmesi gereken kelimeler (sonraki_tekrar_tarihi <= bugün)
    bugun_tekrar = fetch_dataframe(
        "SELECT ingilizce_terim, turkce_anlam, kategori, dogru_bilme_sayisi, sonraki_tekrar_tarihi "
        "FROM kelimeler WHERE date(sonraki_tekrar_tarihi) <= date(?) ORDER BY sonraki_tekrar_tarihi ASC",
        (today_str,)
    )

    st.subheader("🔁 Bugün Tekrar Edilmesi Gereken Kelimeler")
    if not bugun_tekrar.empty:
        st.dataframe(bugun_tekrar, use_container_width=True)
    else:
        st.success("Bugün için tekrar edilmesi gereken kelime yok.")

elif sekme == "Yeni Veri Girişi":
    st.title("📝 Yeni Veri Girişi")

    tab1, tab2 = st.tabs(["Kelime Ekle", "Ders Notu Ekle"])

    with tab1:
        st.subheader("Yeni Kelime Ekle")
        with st.form("kelime_ekle_formu", clear_on_submit=True):
            ingilizce_terim = st.text_input("İngilizce Terim")
            turkce_anlam = st.text_input("Türkçe Anlam")
            kategori = st.selectbox("Kategori", ["Teknik", "Günlük", "İş"])
            kaydet_kelime = st.form_submit_button("Kaydet")

            if kaydet_kelime:
                if ingilizce_terim.strip() == "" or turkce_anlam.strip() == "":
                    st.warning("Lütfen gerekli alanları doldurunuz.")
                else:
                    eklenme_tarihi = today_str
                    sonraki_tekrar_tarihi = (today + timedelta(days=0)).strftime('%Y-%m-%d')
                    insert_query = """
                        INSERT INTO kelimeler (ingilizce_terim, turkce_anlam, kategori, dogru_bilme_sayisi, eklenme_tarihi, sonraki_tekrar_tarihi)
                        VALUES (?, ?, ?, 0, ?, ?)
                    """
                    try:
                        execute_query(insert_query, (ingilizce_terim.strip(), turkce_anlam.strip(), kategori, eklenme_tarihi, sonraki_tekrar_tarihi))
                        st.success(f"'{ingilizce_terim.strip()}' kelimesi başarıyla eklendi.")
                    except Exception as e:
                        st.error("Bir hata oluştu: " + str(e))

    with tab2:
        st.subheader("Yeni Ders Notu Ekle")
        with st.form("dersnotu_ekle_formu", clear_on_submit=True):
            konu = st.text_input("Konu Başlığı")
            kilit_cumleler = st.text_area("Kilit Cümleler", height=120)
            kaydet_not = st.form_submit_button("Kaydet")

            if kaydet_not:
                if konu.strip() == "" or kilit_cumleler.strip() == "":
                    st.warning("Lütfen gerekli alanları doldurunuz.")
                else:
                    tarih = today_str
                    insert_query = """
                        INSERT INTO ders_notlari (tarih, konu, kilit_cumleler)
                        VALUES (?, ?, ?)
                    """
                    try:
                        execute_query(insert_query, (tarih, konu.strip(), kilit_cumleler.strip()))
                        st.success(f"'{konu.strip()}' başlığıyla ders notu başarıyla eklendi.")
                    except Exception as e:
                        st.error("Bir hata oluştu: " + str(e))

elif sekme == "Veritabanı İzleme":
    # --- YENİ EKLENEN HIZLI GİRİŞ TERMİNALİ ---
    with st.expander("➕ Hızlı Kelime Ekleme Terminali"):
        with st.form("hizli_ekle_formu"):
            c1, c2, c3 = st.columns(3)
            with c1: ing_hizli = st.text_input("İngilizce")
            with c2: tr_hizli = st.text_input("Türkçe")
            with c3: kat_hizli = st.selectbox("Kategori", ["Teknik", "Günlük", "İş"])

            if st.form_submit_button("Hızlı Kaydet"):
                if ing_hizli and tr_hizli:
                    bugun = datetime.now().strftime('%Y-%m-%d')
                    execute_query("""
                        INSERT INTO kelimeler (ingilizce_terim, turkce_anlam, kategori, dogru_bilme_sayisi, eklenme_tarihi, sonraki_tekrar_tarihi)
                        VALUES (?, ?, ?, 0, ?, ?)
                    """, (ing_hizli.strip(), tr_hizli.strip(), kat_hizli, bugun, bugun))
                    st.success("✅ Kelime veritabanına işlendi!")
                    st.rerun() # Sayfayı yenile ki yeni kelime tabloda hemen görünsün
                else:
                    st.warning("Boş alan bırakma!")
    # ------------------------------------------
    st.title("🗄️ Veritabanı İzleme")
    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Tüm Kelimeler")
        kelimeler_df = fetch_dataframe(
            "SELECT ingilizce_terim, turkce_anlam, kategori, dogru_bilme_sayisi, eklenme_tarihi, sonraki_tekrar_tarihi FROM kelimeler ORDER BY eklenme_tarihi DESC"
        )
        if kelimeler_df.empty:
            st.info("Henüz kelime eklenmemiş.")
        else:
            st.dataframe(kelimeler_df, use_container_width=True)

    with col2:
        st.subheader("Tüm Ders Notları")
        dersnotlari_df = fetch_dataframe(
            "SELECT tarih, konu, kilit_cumleler FROM ders_notlari ORDER BY tarih DESC"
        )
        if dersnotlari_df.empty:
            st.info("Henüz ders notu eklenmemiş.")
        else:
            st.dataframe(dersnotlari_df, use_container_width=True)