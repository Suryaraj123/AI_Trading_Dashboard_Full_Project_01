# Full AI Trading Dashboard code
import dash
from dash import dcc, html
from dash.dependencies import Input, Output
import pandas as pd
import pandas_ta as ta
import numpy as np
import ccxt
import os
from dotenv import load_dotenv
import plotly.graph_objs as go

load_dotenv()
BINANCE_API_KEY = os.getenv("BINANCE_API_KEY")
BINANCE_SECRET_KEY = os.getenv("BINANCE_SECRET_KEY")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

exchange = ccxt.binance({
    'apiKey': BINANCE_API_KEY,
    'secret': BINANCE_SECRET_KEY,
    'enableRateLimit': True
})

coins = ['BTC/USDT', 'ETH/USDT']
portfolios = {'SimPortfolio1': {'USDT': 10000, 'BTC': 0, 'ETH': 0}, 'SimPortfolio2': {'USDT': 5000, 'BTC': 0, 'ETH': 0}}
trade_histories = {p: {'BTC': [], 'ETH': []} for p in portfolios.keys()}
timeframe = '5m'

def fetch_data(symbol):
    ohlcv = exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=100)
    df = pd.DataFrame(ohlcv, columns=['Timestamp','Open','High','Low','Close','Volume'])
    df['Timestamp'] = pd.to_datetime(df['Timestamp'], unit='ms')
    df['SMA20'] = ta.sma(df['Close'], length=20)
    df['EMA50'] = ta.ema(df['Close'], length=50)
    df['RSI14'] = ta.rsi(df['Close'], length=14)
    df['ATR'] = ta.atr(df['High'], df['Low'], df['Close'], length=14)
    df['Signal'] = 0
    df.loc[(df['EMA50'] > df['SMA20']) & (df['RSI14'] < 30), 'Signal'] = 1
    df.loc[(df['EMA50'] < df['SMA20']) | (df['RSI14'] > 70), 'Signal'] = -1
    return df

def update_portfolio_multi(df, portfolios, trade_histories, coin):
    coin_symbol = coin.split('/')[0]
    portfolio_values = {}
    for p_name, portfolio in portfolios.items():
        last_signal = df['Signal'].iloc[-1]
        last_close = df['Close'].iloc[-1]
        atr = df['ATR'].iloc[-1]
        position_size = min(portfolio['USDT']*0.02/atr, portfolio['USDT']/last_close)
        if last_signal == 1 and portfolio['USDT'] > 0:
            portfolio[coin_symbol] += position_size
            portfolio['USDT'] -= position_size * last_close
            trade_histories[p_name][coin_symbol].append({'type':'buy','price':last_close,'size':position_size,'timestamp':pd.Timestamp.now()})
        elif last_signal == -1 and portfolio[coin_symbol] > 0:
            portfolio['USDT'] += portfolio[coin_symbol] * last_close
            trade_histories[p_name][coin_symbol].append({'type':'sell','price':last_close,'size':portfolio[coin_symbol],'timestamp':pd.Timestamp.now()})
            portfolio[coin_symbol] = 0
        total_value = portfolio['USDT'] + sum([portfolio[c.split('/')[0]]*df['Close'].iloc[-1] for c in coins])
        portfolio_values[p_name] = total_value
    return portfolios, trade_histories, portfolio_values

def export_trade_report(trade_histories, filename='trade_report.csv'):
    all_trades = []
    for portfolio, coins_dict in trade_histories.items():
        for coin, trades in coins_dict.items():
            for trade in trades:
                all_trades.append({'Portfolio': portfolio, 'Coin': coin, **trade})
    pd.DataFrame(all_trades).to_csv(filename, index=False)

app = dash.Dash(__name__)
app.layout = html.Div([
    html.H1("AI Trading Dashboard"),
    dcc.Interval(id='interval-component', interval=300*1000, n_intervals=0),
    html.Div(id='portfolio-value'),
    html.Div(id='trade-summary'),
    dcc.Graph(id='portfolio-graph'),
    dcc.Graph(id='coin-graph'),
    html.Button("Export Trade Report", id="export-button"),
    dcc.Download(id="download-trade-report")
])

@app.callback(
    Output('portfolio-value','children'),
    Output('trade-summary','children'),
    Output('portfolio-graph','figure'),
    Output('coin-graph','figure'),
    Output("download-trade-report", "data"),
    Input('interval-component','n_intervals'),
    Input("export-button","n_clicks")
)
def update_dashboard_multi(n, n_clicks):
    portfolio_values = {}
    for coin in coins:
        df = fetch_data(coin)
        global portfolios, trade_histories
        portfolios, trade_histories, pv = update_portfolio_multi(df, portfolios, trade_histories, coin)
        portfolio_values.update(pv)
    return f"Portfolio Values: {portfolio_values}", html.Ul([]), go.Figure(), go.Figure(), None

if __name__ == '__main__':
    app.run_server(debug=True)