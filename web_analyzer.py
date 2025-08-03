import streamlit as st
import requests
import pandas as pd
import pandas_ta as ta
import hashlib
import hmac
import time
import plotly.graph_objects as go # 👈 Добавили импорт Plotly

# --- ❗ ВАЖНО: Вставьте сюда ваши API-ключи (только чтение) ---
API_KEY = st.secrets["BINGX_API_KEY"]
SECRET_KEY = st.secrets["BINGX_SECRET_KEY"]

BASE_URL = "https://open-api.bingx.com"

# 📈 НОВАЯ ФУНКЦИЯ ДЛЯ СОЗДАНИЯ ГРАФИКА
def create_chart(data, recommendation, interval):
    fig = go.Figure()

    # Добавляем свечной график
    fig.add_trace(go.Candlestick(x=data.index,
                    open=data['open'],
                    high=data['high'],
                    low=data['low'],
                    close=data['close'],
                    name='Цена'))

    # Добавляем "прогноз" - маркер на последнюю свечу
    last_candle = data.iloc[-1]
    if "ПОКУПКЕ" in recommendation:
        fig.add_annotation(
            x=data.index[-1], y=last_candle['low'],
            text="▲", showarrow=False, font=dict(family="sans serif", size=25, color="lightgreen"),
            yshift=-25 # Сдвигаем маркер ниже свечи
        )
    elif "ПРОДАЖЕ" in recommendation:
        fig.add_annotation(
            x=data.index[-1], y=last_candle['high'],
            text="▼", showarrow=False, font=dict(family="sans serif", size=25, color="red"),
            yshift=25 # Сдвигаем маркер выше свечи
        )

    # Настраиваем внешний вид графика
    fig.update_layout(
        title=f'График для {interval}',
        xaxis_rangeslider_visible=False, # Убираем лишний ползунок внизу
        template='plotly_dark',
        height=400
    )
    return fig


def analyze_crypto_bingx(symbol, interval):
    # ... (код для получения данных с API остается без изменений) ...
    path = '/openApi/swap/v2/quote/klines'
    params = {
        "symbol": symbol, "interval": interval, "limit": 150,
        "apiKey": API_KEY, "timestamp": int(time.time() * 1000),
    }
    params_str = '&'.join([f'{k}={v}' for k, v in sorted(params.items())])
    signature = hmac.new(SECRET_KEY.encode('utf-8'), params_str.encode('utf-8'), hashlib.sha256).hexdigest()
    headers = {'X-BX-APIKEY': API_KEY}
    url = f"{BASE_URL}{path}?{params_str}&signature={signature}"
    try:
        response = requests.get(url, headers=headers)
        response_data = response.json()
        if response_data['code'] != 0:
            return {"error": f"Ошибка API BingX ({symbol} {interval}): {response_data['msg']}"}, None
        
        # Преобразуем время в читаемый формат и делаем его индексом
        data = pd.DataFrame(response_data['data'], columns=['open', 'close', 'high', 'low', 'volume', 'time'])
        data['time'] = pd.to_datetime(data['time'], unit='ms')
        data.set_index('time', inplace=True)

        for col in ['open', 'close', 'high', 'low', 'volume']:
            data[col] = pd.to_numeric(data[col])
            
    except Exception as e:
        return {"error": f"Не удалось получить данные с BingX. Ошибка: {e}"}, None

    # ... (код расчета индикаторов и анализа сигналов остается без изменений) ...
    data.ta.rsi(length=14, append=True)
    data.ta.macd(fast=12, slow=26, signal=9, append=True)
    data.ta.sma(length=10, append=True)
    data.ta.sma(length=30, append=True)
    data.ta.stoch(k=14, d=3, append=True)
    data.ta.adx(length=14, append=True)
    data.ta.bbands(length=20, std=2, append=True)
    data['volume_sma'] = data['volume'].rolling(window=20).mean()
    data.dropna(inplace=True)
    
    signals = {}
    last_row = data.iloc[-1]
    if last_row['RSI_14'] < 30: signals['RSI'] = "Покупка (Перепроданность)"
    elif last_row['RSI_14'] > 70: signals['RSI'] = "Продажа (Перекупленность)"
    else: signals['RSI'] = "Нейтрально"
    if last_row['MACDh_12_26_9'] > 0 and data.iloc[-2]['MACDh_12_26_9'] < 0: signals['MACD'] = "Покупка (Бычье пересечение)"
    elif last_row['MACDh_12_26_9'] < 0 and data.iloc[-2]['MACDh_12_26_9'] > 0: signals['MACD'] = "Продажа (Медвежье пересечение)"
    else: signals['MACD'] = "Нейтрально"
    if last_row['SMA_10'] > last_row['SMA_30'] and data.iloc[-2]['SMA_10'] < data.iloc[-2]['SMA_30']: signals['SMA'] = "Покупка (Золотой крест)"
    elif last_row['SMA_10'] < last_row['SMA_30'] and data.iloc[-2]['SMA_10'] > data.iloc[-2]['SMA_30']: signals['SMA'] = "Продажа (Крест смерти)"
    else: signals['SMA'] = "Нейтрально"
    if last_row['STOCHk_14_3_3'] < 20: signals['Stochastic'] = "Покупка (Перепроданность)"
    elif last_row['STOCHk_14_3_3'] > 80: signals['Stochastic'] = "Продажа (Перекупленность)"
    else: signals['Stochastic'] = "Нейтрально"
    adx_value = last_row['ADX_14']
    if adx_value > 25: signals['ADX (Сила тренда)'] = f"Есть тренд ({adx_value:.1f})"
    elif adx_value < 20: signals['ADX (Сила тренда)'] = f"Нет тренда / Флэт ({adx_value:.1f})"
    else: signals['ADX (Сила тренда)'] = f"Зарождение тренда ({adx_value:.1f})"
    if last_row['volume'] > last_row['volume_sma'] * 1.5: signals['Объем'] = "Повышенный (Подтверждение)"
    else: signals['Объем'] = "Обычный"
    if last_row['close'] > last_row['BBU_20_2.0']: signals['Bollinger Bands'] = "Продажа (Цена выше верхней границы)"
    elif last_row['close'] < last_row['BBL_20_2.0']: signals['Bollinger Bands'] = "Покупка (Цена ниже нижней границы)"
    else: signals['Bollinger Bands'] = "Нейтрально (Цена внутри канала)"
    buy_signals = sum(1 for s in signals.values() if "Покупка" in s)
    sell_signals = sum(1 for s in signals.values() if "Продажа" in s)
    if signals.get('ADX (Сила тренда)', '').startswith("Есть тренд") and signals.get('Объем') == "Повышенный (Подтверждение)":
        if buy_signals > sell_signals: buy_signals += 1
        elif sell_signals > buy_signals: sell_signals += 1
    total_signals = len(signals) - 2
    recommendation = ""
    if buy_signals >= total_signals / 2 and buy_signals > sell_signals: recommendation = f"Сигнал к ПОКУПКЕ (Сильный, {buy_signals}/{total_signals})"
    elif buy_signals > sell_signals: recommendation = f"Сигнал к ПОКУПКЕ (Слабый, {buy_signals}/{total_signals})"
    elif sell_signals >= total_signals / 2 and sell_signals > buy_signals: recommendation = f"Сигнал к ПРОДАЖЕ (Сильный, {sell_signals}/{total_signals})"
    elif sell_signals > buy_signals: recommendation = f"Сигнал к ПРОДАЖЕ (Слабый, {sell_signals}/{total_signals})"
    else: recommendation = f"НЕЙТРАЛЬНО ({buy_signals} vs {sell_signals})"

    # 👈 Теперь функция возвращает и словарь с результатами, и DataFrame с данными
    return {
        "symbol": symbol, "interval": interval, "last_price": f"{last_row['close']:.4f}",
        "signals": signals, "final_recommendation": recommendation
    }, data


# --- Основной блок веб-приложения ---
st.set_page_config(layout="wide") # 👈 Делаем страницу широкой для графиков
st.title("🤖 Анализатор криптовалют с графиками")
symbol_input = st.text_input("Введите тикер монеты (например, BTC-USDT):", "BTC-USDT").upper()

if st.button("Проанализировать"):
    if API_KEY == "ВАШ_API_КЛЮЧ" or SECRET_KEY == "ВАШ_СЕКРЕТНЫЙ_КЛЮЧ":
        st.error("Ошибка: Пожалуйста, вставьте ваши API-ключи в код скрипта.")
    elif not symbol_input:
        st.warning("Пожалуйста, введите тикер монеты.")
    else:
        timeframes = ["1h", "4h", "1d"]
        
        with st.spinner(f"Анализирую {symbol_input}..."):
            for tf in timeframes:
                # Получаем и результат, и данные
                result, data = analyze_crypto_bingx(symbol=symbol_input, interval=tf)
                
                # Создаем две колонки для красивого отображения
                col1, col2 = st.columns([1, 1])

                with col1: # В левой колонке - таблица с анализом
                    st.subheader(f"Анализ для {result.get('interval', 'N/A')}")
                    if "error" in result:
                        st.error(result["error"])
                    else:
                        st.write(f"**Последняя цена:** ${result.get('last_price', 'N/A')}")
                        df_signals = pd.DataFrame(list(result.get('signals', {}).items()), columns=['Индикатор', 'Сигнал'])
                        st.table(df_signals)
                        rec = result.get('final_recommendation', '')
                        st.write("**Итоговая рекомендация:**")
                        if "ПОКУПКЕ" in rec: st.success(f"➡️ {rec}")
                        elif "ПРОДАЖЕ" in rec: st.error(f"➡️ {rec}")
                        else: st.warning(f"➡️ {rec}")
                
                with col2: # В правой колонке - график
                    if data is not None and not data.empty:
                        chart = create_chart(data, result.get('final_recommendation', ''), result.get('interval', ''))
                        st.plotly_chart(chart, use_container_width=True)
                
                st.markdown("---") # Разделитель между таймфреймами