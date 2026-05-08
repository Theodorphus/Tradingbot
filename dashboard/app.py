import os
import threading

from flask import Flask, jsonify, redirect, render_template, request, url_for

from config import DashboardConfig
from dashboard.news_fetcher import NewsFetcher
from dashboard.paper_engine import PaperEngine
from dashboard.signal_store import SignalStore

_news_lock = threading.Lock()


def create_app(config: DashboardConfig) -> Flask:
    app = Flask(__name__, template_folder="templates")
    app.config["SECRET_KEY"] = os.urandom(24)

    signal_store = SignalStore(config.signal_file)
    news_fetcher = NewsFetcher()
    paper_engine = PaperEngine(config, signal_store)

    app.dashboard_config = config
    app.signal_store = signal_store
    app.news_fetcher = news_fetcher
    app.paper_engine = paper_engine
    app.news_cache = []

    # Initial news fetch (synchronous, before scheduler starts)
    _do_refresh_news(app)

    from apscheduler.schedulers.background import BackgroundScheduler
    scheduler = BackgroundScheduler(daemon=True)
    paper_engine.start(scheduler)
    scheduler.add_job(
        lambda: _do_refresh_news(app),
        "interval",
        seconds=config.news_refresh_interval,
        id="news_refresh",
        max_instances=1,
        replace_existing=True,
    )
    scheduler.start()
    app.scheduler = scheduler

    @app.get("/")
    def index():
        status = app.paper_engine.get_status()
        with _news_lock:
            news_items = list(app.news_cache)
        sentiment = app.news_fetcher.net_sentiment(news_items)
        signal_history = app.signal_store.get_history(limit=20)
        pending = app.signal_store.get_pending()
        return render_template(
            "index.html",
            status=status,
            news=news_items[:30],
            sentiment=sentiment,
            signal_history=signal_history,
            pending=pending,
            config=config,
        )

    @app.post("/signal/buy")
    def signal_buy():
        app.signal_store.write_signal("buy")
        return redirect(url_for("index"))

    @app.post("/signal/sell")
    def signal_sell():
        app.signal_store.write_signal("sell")
        return redirect(url_for("index"))

    @app.post("/signal/cancel")
    def signal_cancel():
        app.signal_store.clear_pending()
        return redirect(url_for("index"))

    @app.post("/news/<item_id>/override")
    def news_override(item_id: str):
        sentiment = request.form.get("sentiment", "neutral")
        if sentiment in ("bullish", "bearish", "neutral"):
            app.news_fetcher.set_override(item_id, sentiment)
        return redirect(url_for("index"))

    @app.get("/api/status")
    def api_status():
        status = app.paper_engine.get_status()
        with _news_lock:
            news_items = list(app.news_cache)
        sentiment = app.news_fetcher.net_sentiment(news_items)
        return jsonify({"portfolio": status, "sentiment": sentiment})

    @app.get("/api/news")
    def api_news():
        with _news_lock:
            items = [
                {
                    "id": n.id,
                    "title": n.title,
                    "url": n.url,
                    "source": n.source,
                    "published_at": n.published_at,
                    "score": n.effective_score,
                    "confidence": n.auto_confidence,
                }
                for n in app.news_cache[:30]
            ]
        return jsonify(items)

    return app


def _do_refresh_news(app: Flask) -> None:
    try:
        items = app.news_fetcher.fetch_all()
        with _news_lock:
            app.news_cache = items
    except Exception:
        pass
