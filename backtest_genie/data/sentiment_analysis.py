# backtest_genie/data/sentiment_analysis.py

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Union, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
import logging
import requests
import json
import sqlite3
import re
import asyncio
import aiohttp
from textblob import TextBlob
import nltk
from nltk.sentiment import SentimentIntensityAnalyzer
import tweepy
import praw  # Reddit API
from newsapi import NewsApiClient

logger = logging.getLogger(__name__)

# Download required NLTK data
try:
    nltk.download('vader_lexicon', quiet=True)
    nltk.download('punkt', quiet=True)
except:
    logger.warning("Could not download NLTK data")


class SentimentSource(Enum):
    NEWS = "news"
    TWITTER = "twitter"
    REDDIT = "reddit"
    TELEGRAM = "telegram"
    FINANCIAL_BLOGS = "financial_blogs"
    ANALYST_REPORTS = "analyst_reports"
    EARNINGS_CALLS = "earnings_calls"


class SentimentPolarity(Enum):
    VERY_NEGATIVE = "very_negative"
    NEGATIVE = "negative"
    NEUTRAL = "neutral"
    POSITIVE = "positive"
    VERY_POSITIVE = "very_positive"


@dataclass
class SentimentData:
    """Sentiment analysis result"""
    symbol: str
    source: SentimentSource
    timestamp: datetime
    text: str
    sentiment_score: float  # -1 to 1
    polarity: SentimentPolarity
    confidence: float  # 0 to 1
    volume: int = 1  # Number of mentions/articles
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'symbol': self.symbol,
            'source': self.source.value,
            'timestamp': self.timestamp.isoformat(),
            'text': self.text[:500],  # Truncate for storage
            'sentiment_score': self.sentiment_score,
            'polarity': self.polarity.value,
            'confidence': self.confidence,
            'volume': self.volume,
            'metadata': json.dumps(self.metadata)
        }


class SentimentAnalyzer:
    """Base sentiment analysis engine"""
    
    def __init__(self):
        self.sia = SentimentIntensityAnalyzer()
        self.financial_keywords = self._load_financial_keywords()
    
    def _load_financial_keywords(self) -> Dict[str, float]:
        """Load financial-specific sentiment keywords"""
        return {
            # Positive financial terms
            'bullish': 0.8, 'rally': 0.7, 'surge': 0.8, 'soar': 0.9,
            'outperform': 0.7, 'beat': 0.6, 'exceed': 0.6, 'strong': 0.5,
            'growth': 0.4, 'profit': 0.5, 'gain': 0.6, 'rise': 0.4,
            'upgrade': 0.7, 'buy': 0.6, 'recommend': 0.5,
            
            # Negative financial terms
            'bearish': -0.8, 'crash': -0.9, 'plunge': -0.8, 'tumble': -0.7,
            'underperform': -0.7, 'miss': -0.6, 'disappoint': -0.6,
            'weak': -0.5, 'decline': -0.4, 'loss': -0.5, 'fall': -0.4,
            'downgrade': -0.7, 'sell': -0.6, 'avoid': -0.7,
            
            # Neutral but important
            'earnings': 0.0, 'revenue': 0.0, 'guidance': 0.0, 'forecast': 0.0
        }
    
    def analyze_text(self, text: str, symbol: str = None) -> Tuple[float, float]:
        """
        Analyze sentiment of text
        
        Returns:
            Tuple of (sentiment_score, confidence)
        """
        if not text or len(text.strip()) < 3:
            return 0.0, 0.0
        
        # Clean text
        cleaned_text = self._clean_text(text)
        
        # VADER sentiment analysis
        vader_scores = self.sia.polarity_scores(cleaned_text)
        vader_compound = vader_scores['compound']
        
        # TextBlob sentiment analysis
        try:
            blob = TextBlob(cleaned_text)
            textblob_polarity = blob.sentiment.polarity
        except:
            textblob_polarity = 0.0
        
        # Financial keyword analysis
        financial_score = self._analyze_financial_keywords(cleaned_text)
        
        # Combine scores with weights
        combined_score = (
            0.4 * vader_compound +
            0.3 * textblob_polarity +
            0.3 * financial_score
        )
        
        # Calculate confidence based on agreement between methods
        score_variance = np.var([vader_compound, textblob_polarity, financial_score])
        confidence = max(0.1, 1.0 - score_variance)
        
        # Adjust for symbol-specific context if provided
        if symbol:
            combined_score = self._adjust_for_symbol_context(combined_score, text, symbol)
        
        return float(np.clip(combined_score, -1.0, 1.0)), float(confidence)
    
    def _clean_text(self, text: str) -> str:
        """Clean and preprocess text"""
        # Remove URLs
        text = re.sub(r'http\S+|www\S+|https\S+', '', text, flags=re.MULTILINE)
        
        # Remove special characters but keep important punctuation
        text = re.sub(r'[^\w\s\.\!\?\,\-\$\%]', ' ', text)
        
        # Remove extra whitespace
        text = ' '.join(text.split())
        
        return text.lower()
    
    def _analyze_financial_keywords(self, text: str) -> float:
        """Analyze financial-specific keywords"""
        words = text.split()
        total_score = 0.0
        keyword_count = 0
        
        for word in words:
            if word in self.financial_keywords:
                total_score += self.financial_keywords[word]
                keyword_count += 1
        
        if keyword_count == 0:
            return 0.0
        
        # Normalize by keyword count and apply dampening
        avg_score = total_score / keyword_count
        return np.tanh(avg_score)  # Tanh for smooth normalization
    
    def _adjust_for_symbol_context(self, score: float, text: str, symbol: str) -> float:
        """Adjust sentiment based on symbol-specific context"""
        # Check if symbol is mentioned in text
        symbol_mentioned = symbol.lower() in text.lower()
        
        if symbol_mentioned:
            # If symbol is directly mentioned, give more weight to the sentiment
            return score * 1.2
        else:
            # If symbol not mentioned, reduce confidence
            return score * 0.8
    
    def classify_polarity(self, sentiment_score: float) -> SentimentPolarity:
        """Classify sentiment score into polarity categories"""
        if sentiment_score <= -0.6:
            return SentimentPolarity.VERY_NEGATIVE
        elif sentiment_score <= -0.2:
            return SentimentPolarity.NEGATIVE
        elif sentiment_score >= 0.6:
            return SentimentPolarity.VERY_POSITIVE
        elif sentiment_score >= 0.2:
            return SentimentPolarity.POSITIVE
        else:
            return SentimentPolarity.NEUTRAL


class NewsDataProvider:
    """News data provider for sentiment analysis"""
    
    def __init__(self, api_key: str):
        self.client = NewsApiClient(api_key=api_key)
        self.rate_limit_delay = 1.0
    
    async def fetch_news(self, symbol: str, company_name: str = None,
                        days_back: int = 7) -> List[Dict[str, Any]]:
        """Fetch news articles for a symbol"""
        
        # Build search query
        query_terms = [symbol]
        if company_name:
            query_terms.append(f'"{company_name}"')
        
        query = ' OR '.join(query_terms)
        
        # Calculate date range
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days_back)
        
        try:
            # Fetch news articles
            articles = self.client.get_everything(
                q=query,
                from_param=start_date.strftime('%Y-%m-%d'),
                to=end_date.strftime('%Y-%m-%d'),
                language='en',
                sort_by='publishedAt',
                page_size=100
            )
            
            return articles.get('articles', [])
            
        except Exception as e:
            logger.error(f"Error fetching news for {symbol}: {e}")
            return []


class TwitterDataProvider:
    """Twitter data provider for sentiment analysis"""
    
    def __init__(self, bearer_token: str):
        self.client = tweepy.Client(bearer_token=bearer_token)
        self.rate_limit_delay = 1.0
    
    async def fetch_tweets(self, symbol: str, company_name: str = None,
                          max_results: int = 100) -> List[Dict[str, Any]]:
        """Fetch tweets mentioning the symbol"""
        
        # Build search query
        query_terms = [f"${symbol}", symbol]
        if company_name:
            query_terms.append(f'"{company_name}"')
        
        query = ' OR '.join(query_terms)
        query += ' -is:retweet lang:en'  # Exclude retweets, English only
        
        try:
            tweets = tweepy.Paginator(
                self.client.search_recent_tweets,
                query=query,
                max_results=min(max_results, 100),
                tweet_fields=['created_at', 'author_id', 'public_metrics']
            ).flatten(limit=max_results)
            
            tweet_data = []
            for tweet in tweets:
                tweet_data.append({
                    'id': tweet.id,
                    'text': tweet.text,
                    'created_at': tweet.created_at,
                    'author_id': tweet.author_id,
                    'metrics': tweet.public_metrics
                })
            
            return tweet_data
            
        except Exception as e:
            logger.error(f"Error fetching tweets for {symbol}: {e}")
            return []


class RedditDataProvider:
    """Reddit data provider for sentiment analysis"""
    
    def __init__(self, client_id: str, client_secret: str, user_agent: str):
        self.reddit = praw.Reddit(
            client_id=client_id,
            client_secret=client_secret,
            user_agent=user_agent
        )
    
    async def fetch_reddit_posts(self, symbol: str, subreddits: List[str] = None,
                               limit: int = 100) -> List[Dict[str, Any]]:
        """Fetch Reddit posts mentioning the symbol"""
        
        if subreddits is None:
            subreddits = ['investing', 'stocks', 'SecurityAnalysis', 'ValueInvesting']
        
        posts_data = []
        
        try:
            for subreddit_name in subreddits:
                subreddit = self.reddit.subreddit(subreddit_name)
                
                # Search for posts mentioning the symbol
                for post in subreddit.search(symbol, limit=limit//len(subreddits)):
                    posts_data.append({
                        'id': post.id,
                        'title': post.title,
                        'text': post.selftext,
                        'score': post.score,
                        'created_utc': datetime.fromtimestamp(post.created_utc),
                        'subreddit': subreddit_name,
                        'num_comments': post.num_comments
                    })
            
            return posts_data
            
        except Exception as e:
            logger.error(f"Error fetching Reddit posts for {symbol}: {e}")
            return []


class SentimentDataManager:
    """Comprehensive sentiment data management system"""
    
    def __init__(self, db_path: str = "sentiment_data.db"):
        self.db_path = db_path
        self.analyzer = SentimentAnalyzer()
        self.providers = {}
        self.conn = None
        self._initialize_database()
    
    def _initialize_database(self):
        """Initialize SQLite database for sentiment data"""
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        
        # Create tables
        self.conn.execute('''
            CREATE TABLE IF NOT EXISTS sentiment_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                source TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                text TEXT,
                sentiment_score REAL NOT NULL,
                polarity TEXT NOT NULL,
                confidence REAL NOT NULL,
                volume INTEGER DEFAULT 1,
                metadata TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Create aggregated sentiment table
        self.conn.execute('''
            CREATE TABLE IF NOT EXISTS sentiment_aggregated (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                date TEXT NOT NULL,
                source TEXT NOT NULL,
                avg_sentiment REAL NOT NULL,
                weighted_sentiment REAL NOT NULL,
                total_volume INTEGER NOT NULL,
                positive_count INTEGER DEFAULT 0,
                negative_count INTEGER DEFAULT 0,
                neutral_count INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(symbol, date, source)
            )
        ''')
        
        # Create indexes
        self.conn.execute('CREATE INDEX IF NOT EXISTS idx_symbol_timestamp ON sentiment_data(symbol, timestamp)')
        self.conn.execute('CREATE INDEX IF NOT EXISTS idx_sentiment_agg ON sentiment_aggregated(symbol, date)')
        
        self.conn.commit()
    
    def add_provider(self, name: str, provider: Any):
        """Add a sentiment data provider"""
        self.providers[name] = provider
        logger.info(f"Added sentiment provider: {name}")
    
    async def update_sentiment_data(self, symbol: str, company_name: str = None,
                                  sources: List[SentimentSource] = None):
        """Update sentiment data for a symbol from multiple sources"""
        
        if sources is None:
            sources = [SentimentSource.NEWS, SentimentSource.TWITTER, SentimentSource.REDDIT]
        
        for source in sources:
            try:
                if source == SentimentSource.NEWS and 'news' in self.providers:
                    await self._update_news_sentiment(symbol, company_name)
                elif source == SentimentSource.TWITTER and 'twitter' in self.providers:
                    await self._update_twitter_sentiment(symbol, company_name)
                elif source == SentimentSource.REDDIT and 'reddit' in self.providers:
                    await self._update_reddit_sentiment(symbol, company_name)
                
            except Exception as e:
                logger.error(f"Error updating {source.value} sentiment for {symbol}: {e}")
        
        # Aggregate daily sentiment
        self._aggregate_daily_sentiment(symbol)
    
    async def _update_news_sentiment(self, symbol: str, company_name: str = None):
        """Update sentiment from news sources"""
        if 'news' not in self.providers:
            return
        
        provider = self.providers['news']
        articles = await provider.fetch_news(symbol, company_name)
        
        for article in articles:
            if not article.get('title') and not article.get('description'):
                continue
            
            # Combine title and description
            text = f"{article.get('title', '')} {article.get('description', '')}"
            
            # Analyze sentiment
            sentiment_score, confidence = self.analyzer.analyze_text(text, symbol)
            polarity = self.analyzer.classify_polarity(sentiment_score)
            
            # Create sentiment data
            sentiment_data = SentimentData(
                symbol=symbol,
                source=SentimentSource.NEWS,
                timestamp=datetime.fromisoformat(article['publishedAt'].replace('Z', '+00:00')),
                text=text,
                sentiment_score=sentiment_score,
                polarity=polarity,
                confidence=confidence,
                metadata={
                    'url': article.get('url'),
                    'source_name': article.get('source', {}).get('name'),
                    'author': article.get('author')
                }
            )
            
            self._store_sentiment_data(sentiment_data)
    
    async def _update_twitter_sentiment(self, symbol: str, company_name: str = None):
        """Update sentiment from Twitter"""
        if 'twitter' not in self.providers:
            return
        
        provider = self.providers['twitter']
        tweets = await provider.fetch_tweets(symbol, company_name)
        
        for tweet in tweets:
            # Analyze sentiment
            sentiment_score, confidence = self.analyzer.analyze_text(tweet['text'], symbol)
            polarity = self.analyzer.classify_polarity(sentiment_score)
            
            # Create sentiment data
            sentiment_data = SentimentData(
                symbol=symbol,
                source=SentimentSource.TWITTER,
                timestamp=tweet['created_at'],
                text=tweet['text'],
                sentiment_score=sentiment_score,
                polarity=polarity,
                confidence=confidence,
                metadata={
                    'tweet_id': tweet['id'],
                    'author_id': tweet['author_id'],
                    'metrics': tweet.get('metrics', {})
                }
            )
            
            self._store_sentiment_data(sentiment_data)
    
    async def _update_reddit_sentiment(self, symbol: str, company_name: str = None):
        """Update sentiment from Reddit"""
        if 'reddit' not in self.providers:
            return
        
        provider = self.providers['reddit']
        posts = await provider.fetch_reddit_posts(symbol)
        
        for post in posts:
            # Combine title and text
            text = f"{post['title']} {post['text']}"
            
            # Analyze sentiment
            sentiment_score, confidence = self.analyzer.analyze_text(text, symbol)
            polarity = self.analyzer.classify_polarity(sentiment_score)
            
            # Weight by Reddit score
            volume = max(1, post['score'])
            
            # Create sentiment data
            sentiment_data = SentimentData(
                symbol=symbol,
                source=SentimentSource.REDDIT,
                timestamp=post['created_utc'],
                text=text,
                sentiment_score=sentiment_score,
                polarity=polarity,
                confidence=confidence,
                volume=volume,
                metadata={
                    'post_id': post['id'],
                    'subreddit': post['subreddit'],
                    'score': post['score'],
                    'num_comments': post['num_comments']
                }
            )
            
            self._store_sentiment_data(sentiment_data)
    
    def _store_sentiment_data(self, data: SentimentData):
        """Store sentiment data in database"""
        data_dict = data.to_dict()
        
        query = '''
            INSERT INTO sentiment_data (
                symbol, source, timestamp, text, sentiment_score,
                polarity, confidence, volume, metadata
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        '''
        
        self.conn.execute(query, (
            data_dict['symbol'], data_dict['source'], data_dict['timestamp'],
            data_dict['text'], data_dict['sentiment_score'], data_dict['polarity'],
            data_dict['confidence'], data_dict['volume'], data_dict['metadata']
        ))
        
        self.conn.commit()
    
    def _aggregate_daily_sentiment(self, symbol: str):
        """Aggregate sentiment data by day and source"""
        
        # Get recent sentiment data
        query = '''
            SELECT 
                DATE(timestamp) as date,
                source,
                AVG(sentiment_score) as avg_sentiment,
                SUM(sentiment_score * confidence * volume) / SUM(confidence * volume) as weighted_sentiment,
                SUM(volume) as total_volume,
                SUM(CASE WHEN sentiment_score > 0.2 THEN 1 ELSE 0 END) as positive_count,
                SUM(CASE WHEN sentiment_score < -0.2 THEN 1 ELSE 0 END) as negative_count,
                SUM(CASE WHEN sentiment_score BETWEEN -0.2 AND 0.2 THEN 1 ELSE 0 END) as neutral_count
            FROM sentiment_data 
            WHERE symbol = ? AND timestamp >= date('now', '-30 days')
            GROUP BY DATE(timestamp), source
        '''
        
        cursor = self.conn.execute(query, [symbol])
        aggregated_data = cursor.fetchall()
        
        # Store aggregated data
        for row in aggregated_data:
            insert_query = '''
                INSERT OR REPLACE INTO sentiment_aggregated (
                    symbol, date, source, avg_sentiment, weighted_sentiment,
                    total_volume, positive_count, negative_count, neutral_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            '''
            
            self.conn.execute(insert_query, (
                symbol, row['date'], row['source'], row['avg_sentiment'],
                row['weighted_sentiment'], row['total_volume'],
                row['positive_count'], row['negative_count'], row['neutral_count']
            ))
        
        self.conn.commit()
    
    def get_sentiment_data(self, symbol: str, 
                          start_date: datetime = None,
                          end_date: datetime = None,
                          sources: List[SentimentSource] = None,
                          aggregated: bool = True) -> pd.DataFrame:
        """Retrieve sentiment data"""
        
        if aggregated:
            table = "sentiment_aggregated"
            columns = "symbol, date, source, avg_sentiment, weighted_sentiment, total_volume, positive_count, negative_count, neutral_count"
        else:
            table = "sentiment_data"
            columns = "symbol, timestamp, source, sentiment_score, polarity, confidence, volume"
        
        query = f"SELECT {columns} FROM {table} WHERE symbol = ?"
        params = [symbol]
        
        if start_date:
            date_column = "date" if aggregated else "timestamp"
            query += f" AND {date_column} >= ?"
            params.append(start_date.strftime('%Y-%m-%d'))
        
        if end_date:
            date_column = "date" if aggregated else "timestamp"
            query += f" AND {date_column} <= ?"
            params.append(end_date.strftime('%Y-%m-%d'))
        
        if sources:
            placeholders = ','.join(['?' for _ in sources])
            query += f" AND source IN ({placeholders})"
            params.extend([s.value for s in sources])
        
        date_column = "date" if aggregated else "timestamp"
        query += f" ORDER BY {date_column} DESC"
        
        cursor = self.conn.execute(query, params)
        rows = cursor.fetchall()
        
        if not rows:
            return pd.DataFrame()
        
        df = pd.DataFrame([dict(row) for row in rows])
        
        # Convert date columns
        if aggregated:
            df['date'] = pd.to_datetime(df['date'])
        else:
            df['timestamp'] = pd.to_datetime(df['timestamp'])
        
        return df
    
    def get_sentiment_summary(self, symbol: str, days: int = 30) -> Dict[str, Any]:
        """Get sentiment summary for a symbol"""
        
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        
        df = self.get_sentiment_data(symbol, start_date, end_date, aggregated=True)
        
        if df.empty:
            return {'error': 'No sentiment data available'}
        
        # Calculate overall metrics
        total_volume = df['total_volume'].sum()
        avg_sentiment = np.average(df['avg_sentiment'], weights=df['total_volume'])
        weighted_sentiment = np.average(df['weighted_sentiment'], weights=df['total_volume'])
        
        # Calculate sentiment distribution
        total_positive = df['positive_count'].sum()
        total_negative = df['negative_count'].sum()
        total_neutral = df['neutral_count'].sum()
        total_mentions = total_positive + total_negative + total_neutral
        
        # Calculate trend (last 7 days vs previous 7 days)
        recent_df = df[df['date'] >= (end_date - timedelta(days=7))]
        previous_df = df[(df['date'] >= (end_date - timedelta(days=14))) & 
                        (df['date'] < (end_date - timedelta(days=7)))]
        
        recent_sentiment = np.average(recent_df['weighted_sentiment'], weights=recent_df['total_volume']) if not recent_df.empty else 0
        previous_sentiment = np.average(previous_df['weighted_sentiment'], weights=previous_df['total_volume']) if not previous_df.empty else 0
        
        sentiment_trend = recent_sentiment - previous_sentiment
        
        return {
            'symbol': symbol,
            'period_days': days,
            'total_volume': int(total_volume),
            'avg_sentiment': float(avg_sentiment),
            'weighted_sentiment': float(weighted_sentiment),
            'sentiment_distribution': {
                'positive': int(total_positive),
                'negative': int(total_negative),
                'neutral': int(total_neutral),
                'positive_pct': float(total_positive / max(1, total_mentions) * 100),
                'negative_pct': float(total_negative / max(1, total_mentions) * 100),
                'neutral_pct': float(total_neutral / max(1, total_mentions) * 100)
            },
            'sentiment_trend': float(sentiment_trend),
            'trend_direction': 'improving' if sentiment_trend > 0.1 else 'declining' if sentiment_trend < -0.1 else 'stable'
        }
    
    def close(self):
        """Close database connection"""
        if self.conn:
            self.conn.close()