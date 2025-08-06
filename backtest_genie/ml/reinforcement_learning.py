# backtest_genie/ml/reinforcement_learning.py

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.optim as optim
import torch.nn.functional as F
from torch.distributions import Categorical, Normal
from collections import deque, namedtuple
import random
from typing import Dict, List, Optional, Tuple, Union, Any
from dataclasses import dataclass, field
from datetime import datetime
import logging
import pickle
import gym
from gym import spaces
import warnings
warnings.filterwarnings('ignore')

logger = logging.getLogger(__name__)


@dataclass
class RLConfig:
    """Configuration for reinforcement learning agents"""
    state_size: int = 20  # Expanded for risk features
    action_size: int = 11  # Continuous actions: -1 to 1 in 0.2 increments
    learning_rate: float = 0.001
    gamma: float = 0.95  # Discount factor
    epsilon: float = 1.0  # Exploration rate
    epsilon_min: float = 0.01
    epsilon_decay: float = 0.995
    memory_size: int = 50000  # Larger memory for complex strategies
    batch_size: int = 64
    target_update_freq: int = 100
    episodes: int = 2000
    max_steps_per_episode: int = 1000
    device: str = "cuda" if torch.cuda.is_available() else "cpu"
    
    # Risk management parameters
    max_position_size: float = 0.2  # 20% max position
    risk_penalty_weight: float = 0.1
    var_confidence_level: float = 0.95
    max_drawdown_threshold: float = 0.15  # 15%
    
    # Advanced features
    use_attention: bool = True
    use_risk_features: bool = True
    use_sentiment_features: bool = True
    use_fundamental_features: bool = True

Experie
nce = namedtuple('Experience', ['state', 'action', 'reward', 'next_state', 'done'])


class AttentionLayer(nn.Module):
    """Attention mechanism for focusing on important features"""
    
    def __init__(self, input_dim: int, attention_dim: int = 64):
        super(AttentionLayer, self).__init__()
        self.attention_dim = attention_dim
        self.W = nn.Linear(input_dim, attention_dim, bias=False)
        self.U = nn.Linear(attention_dim, 1, bias=False)
        
    def forward(self, x):
        # x shape: (batch_size, seq_len, input_dim)
        u = torch.tanh(self.W(x))  # (batch_size, seq_len, attention_dim)
        scores = self.U(u).squeeze(-1)  # (batch_size, seq_len)
        attention_weights = F.softmax(scores, dim=-1)  # (batch_size, seq_len)
        
        # Apply attention weights
        attended = torch.sum(x * attention_weights.unsqueeze(-1), dim=1)  # (batch_size, input_dim)
        
        return attended, attention_weights


class RiskAwareDQN(nn.Module):
    """Deep Q-Network with risk awareness and attention mechanism"""
    
    def __init__(self, config: RLConfig):
        super(RiskAwareDQN, self).__init__()
        self.config = config
        
        # Feature extraction layers
        self.price_features = nn.Sequential(
            nn.Linear(10, 64),
            nn.ReLU(),
            nn.Dropout(0.2)
        )
        
        self.risk_features = nn.Sequential(
            nn.Linear(5, 32),
            nn.ReLU(),
            nn.Dropout(0.2)
        ) if config.use_risk_features else None
        
        self.sentiment_features = nn.Sequential(
            nn.Linear(3, 16),
            nn.ReLU(),
            nn.Dropout(0.2)
        ) if config.use_sentiment_features else None
        
        self.fundamental_features = nn.Sequential(
            nn.Linear(7, 32),
            nn.ReLU(),
            nn.Dropout(0.2)
        ) if config.use_fundamental_features else None
        
        # Calculate combined feature size
        combined_size = 64  # price features
        if config.use_risk_features:
            combined_size += 32
        if config.use_sentiment_features:
            combined_size += 16
        if config.use_fundamental_features:
            combined_size += 32
        
        # Attention mechanism
        self.attention = AttentionLayer(combined_size) if config.use_attention else None
        
        # Main network
        self.main_network = nn.Sequential(
            nn.Linear(combined_size, 256),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(256, 128),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(128, 64),
            nn.ReLU()
        )
        
        # Dueling DQN architecture
        self.value_stream = nn.Linear(64, 1)
        self.advantage_stream = nn.Linear(64, config.action_size)
        
        # Risk assessment head
        self.risk_head = nn.Sequential(
            nn.Linear(64, 32),
            nn.ReLU(),
            nn.Linear(32, 1),
            nn.Sigmoid()  # Risk score 0-1
        )
        
    def forward(self, state):
        batch_size = state.shape[0]
        
        # Extract different feature types
        price_feat = self.price_features(state[:, :10])
        
        features = [price_feat]
        
        if self.config.use_risk_features and self.risk_features:
            risk_feat = self.risk_features(state[:, 10:15])
            features.append(risk_feat)
        
        if self.config.use_sentiment_features and self.sentiment_features:
            sentiment_feat = self.sentiment_features(state[:, 15:18])
            features.append(sentiment_feat)
        
        if self.config.use_fundamental_features and self.fundamental_features:
            fundamental_feat = self.fundamental_features(state[:, 18:25])
            features.append(fundamental_feat)
        
        # Combine features
        combined = torch.cat(features, dim=1)
        
        # Apply attention if enabled
        if self.attention:
            # Reshape for attention (add sequence dimension)
            combined_seq = combined.unsqueeze(1)  # (batch_size, 1, feature_dim)
            attended, attention_weights = self.attention(combined_seq)
            combined = attended
        
        # Main network processing
        x = self.main_network(combined)
        
        # Dueling DQN
        value = self.value_stream(x)
        advantage = self.advantage_stream(x)
        
        # Combine value and advantage
        q_values = value + (advantage - advantage.mean(dim=1, keepdim=True))
        
        # Risk assessment
        risk_score = self.risk_head(x)
        
        return q_values, risk_score


class RiskAwareTradingEnvironment(gym.Env):
    """Advanced trading environment with risk management integration"""
    
    def __init__(self, data: pd.DataFrame, config: RLConfig, 
                 risk_manager=None, sentiment_data=None, fundamental_data=None):
        super(RiskAwareTradingEnvironment, self).__init__()
        
        self.data = data
        self.config = config
        self.risk_manager = risk_manager
        self.sentiment_data = sentiment_data
        self.fundamental_data = fundamental_data
        
        # Environment parameters
        self.initial_balance = 100000
        self.transaction_cost = 0.001  # 0.1%
        self.slippage = 0.0005  # 0.05%
        
        # Action and observation spaces
        self.action_space = spaces.Discrete(config.action_size)
        self.observation_space = spaces.Box(
            low=-np.inf, high=np.inf, 
            shape=(config.state_size,), dtype=np.float32
        )
        
        # State variables
        self.reset()
        
    def reset(self):
        """Reset environment to initial state"""
        self.current_step = 0
        self.balance = self.initial_balance
        self.position = 0.0  # Current position (-1 to 1)
        self.portfolio_value = self.initial_balance
        self.max_portfolio_value = self.initial_balance
        self.trades_made = 0
        self.total_reward = 0
        
        # Risk tracking
        self.portfolio_history = [self.initial_balance]
        self.returns_history = []
        self.drawdown_history = []
        
        return self._get_state()
    
    def _get_state(self):
        """Get current state representation"""
        if self.current_step >= len(self.data) - 1:
            return np.zeros(self.config.state_size)
        
        # Price features (10 features)
        lookback = min(10, self.current_step + 1)
        prices = self.data['close'].iloc[self.current_step-lookback+1:self.current_step+1].values
        
        if len(prices) < 10:
            prices = np.pad(prices, (10-len(prices), 0), 'constant', constant_values=prices[0])
        
        # Normalize prices
        price_returns = np.diff(prices) / prices[:-1]
        price_features = np.concatenate([
            price_returns,
            [prices[-1] / prices[0] - 1]  # Total return over lookback
        ])
        
        state_features = [price_features]
        
        # Risk features (5 features)
        if self.config.use_risk_features:
            risk_features = self._get_risk_features()
            state_features.append(risk_features)
        
        # Sentiment features (3 features)
        if self.config.use_sentiment_features:
            sentiment_features = self._get_sentiment_features()
            state_features.append(sentiment_features)
        
        # Fundamental features (7 features)
        if self.config.use_fundamental_features:
            fundamental_features = self._get_fundamental_features()
            state_features.append(fundamental_features)
        
        # Portfolio state (remaining features)
        portfolio_features = [
            self.position,
            self.balance / self.initial_balance - 1,
            (self.portfolio_value - self.max_portfolio_value) / self.max_portfolio_value,  # Current drawdown
            len(self.returns_history) / 252 if self.returns_history else 0,  # Time factor
            self.trades_made / 100  # Trade frequency
        ]
        
        state_features.append(np.array(portfolio_features))
        
        # Combine all features
        state = np.concatenate(state_features)
        
        # Pad or truncate to exact state size
        if len(state) < self.config.state_size:
            state = np.pad(state, (0, self.config.state_size - len(state)), 'constant')
        elif len(state) > self.config.state_size:
            state = state[:self.config.state_size]
        
        return state.astype(np.float32)
    
    def _get_risk_features(self):
        """Extract risk-related features"""
        if len(self.returns_history) < 10:
            return np.zeros(5)
        
        returns = np.array(self.returns_history[-252:])  # Last year of returns
        
        # Calculate risk metrics
        volatility = np.std(returns) * np.sqrt(252)
        
        # VaR estimation (simple historical method)
        var_95 = np.percentile(returns, 5) if len(returns) > 20 else 0
        
        # Maximum drawdown
        portfolio_values = np.array(self.portfolio_history[-252:])
        running_max = np.maximum.accumulate(portfolio_values)
        drawdowns = (portfolio_values - running_max) / running_max
        max_drawdown = np.min(drawdowns) if len(drawdowns) > 0 else 0
        
        # Sharpe ratio approximation
        sharpe = np.mean(returns) / np.std(returns) * np.sqrt(252) if np.std(returns) > 0 else 0
        
        # Current risk level (0-1 scale)
        current_risk = min(abs(self.position), 1.0)
        
        return np.array([volatility, var_95, max_drawdown, sharpe, current_risk])
    
    def _get_sentiment_features(self):
        """Extract sentiment features"""
        if self.sentiment_data is None:
            return np.zeros(3)
        
        # Mock sentiment features (would integrate with sentiment analysis module)
        current_sentiment = np.random.normal(0, 0.1)  # Placeholder
        sentiment_trend = np.random.normal(0, 0.05)   # Placeholder
        sentiment_volatility = np.random.uniform(0, 0.2)  # Placeholder
        
        return np.array([current_sentiment, sentiment_trend, sentiment_volatility])
    
    def _get_fundamental_features(self):
        """Extract fundamental features"""
        if self.fundamental_data is None:
            return np.zeros(7)
        
        # Mock fundamental features (would integrate with fundamental data module)
        pe_ratio = np.random.uniform(10, 30)
        pb_ratio = np.random.uniform(1, 5)
        roe = np.random.uniform(0.05, 0.25)
        debt_ratio = np.random.uniform(0.1, 0.8)
        current_ratio = np.random.uniform(0.5, 3.0)
        revenue_growth = np.random.uniform(-0.1, 0.3)
        margin = np.random.uniform(0.05, 0.4)
        
        # Normalize features
        features = np.array([
            (pe_ratio - 20) / 10,  # Normalize around 20
            (pb_ratio - 2.5) / 2.5,
            (roe - 0.15) / 0.1,
            (debt_ratio - 0.4) / 0.4,
            (current_ratio - 1.5) / 1.5,
            revenue_growth / 0.2,
            (margin - 0.2) / 0.2
        ])
        
        return features
    
    def step(self, action):
        """Execute one step in the environment"""
        if self.current_step >= len(self.data) - 1:
            return self._get_state(), 0, True, {}
        
        # Convert discrete action to continuous position change
        action_map = np.linspace(-1, 1, self.config.action_size)
        target_position = action_map[action]
        
        # Apply position size limits
        target_position = np.clip(target_position, -self.config.max_position_size, 
                                self.config.max_position_size)
        
        # Calculate position change
        position_change = target_position - self.position
        
        # Execute trade if significant change
        reward = 0
        if abs(position_change) > 0.01:  # Minimum trade threshold
            reward = self._execute_trade(position_change)
            self.trades_made += 1
        
        # Update portfolio value
        current_price = self.data['close'].iloc[self.current_step]
        next_price = self.data['close'].iloc[self.current_step + 1]
        price_return = (next_price - current_price) / current_price
        
        # Portfolio return
        portfolio_return = self.position * price_return
        self.portfolio_value *= (1 + portfolio_return)
        
        # Update tracking
        self.portfolio_history.append(self.portfolio_value)
        self.returns_history.append(portfolio_return)
        
        # Update max portfolio value for drawdown calculation
        if self.portfolio_value > self.max_portfolio_value:
            self.max_portfolio_value = self.portfolio_value
        
        # Calculate drawdown
        current_drawdown = (self.portfolio_value - self.max_portfolio_value) / self.max_portfolio_value
        self.drawdown_history.append(current_drawdown)
        
        # Add return-based reward
        reward += portfolio_return * 100  # Scale reward
        
        # Risk penalty
        risk_penalty = self._calculate_risk_penalty()
        reward -= risk_penalty
        
        # Update step
        self.current_step += 1
        self.total_reward += reward
        
        # Check if episode is done
        done = (self.current_step >= len(self.data) - 1 or 
                self.portfolio_value < self.initial_balance * 0.5 or  # 50% loss limit
                current_drawdown < -self.config.max_drawdown_threshold)
        
        # Additional info
        info = {
            'portfolio_value': self.portfolio_value,
            'position': self.position,
            'drawdown': current_drawdown,
            'trades_made': self.trades_made,
            'risk_penalty': risk_penalty
        }
        
        return self._get_state(), reward, done, info
    
    def _execute_trade(self, position_change):
        """Execute trade with transaction costs"""
        # Transaction cost
        cost = abs(position_change) * self.transaction_cost * self.portfolio_value
        
        # Slippage cost
        slippage_cost = abs(position_change) * self.slippage * self.portfolio_value
        
        # Update balance and position
        self.balance -= (cost + slippage_cost)
        self.position += position_change
        
        # Return negative cost as immediate penalty
        return -(cost + slippage_cost) / self.portfolio_value * 100
    
    def _calculate_risk_penalty(self):
        """Calculate risk-based penalty"""
        penalty = 0
        
        # Position concentration penalty
        if abs(self.position) > self.config.max_position_size * 0.8:
            penalty += abs(self.position) * 0.1
        
        # Drawdown penalty
        if len(self.drawdown_history) > 0:
            current_drawdown = self.drawdown_history[-1]
            if current_drawdown < -0.05:  # 5% drawdown threshold
                penalty += abs(current_drawdown) * 10
        
        # Volatility penalty
        if len(self.returns_history) > 10:
            recent_vol = np.std(self.returns_history[-10:])
            if recent_vol > 0.02:  # 2% daily volatility threshold
                penalty += recent_vol * 5
        
        return penalty * self.config.risk_penalty_weight


class RiskAwareDQNAgent:
    """Advanced DQN agent with risk management integration"""
    
    def __init__(self, config: RLConfig):
        self.config = config
        self.device = torch.device(config.device)
        
        # Networks
        self.q_network = RiskAwareDQN(config).to(self.device)
        self.target_network = RiskAwareDQN(config).to(self.device)
        self.optimizer = optim.Adam(self.q_network.parameters(), lr=config.learning_rate)
        
        # Experience replay
        self.memory = deque(maxlen=config.memory_size)
        
        # Training parameters
        self.epsilon = config.epsilon
        self.steps_done = 0
        self.episode_rewards = []
        self.episode_risks = []
        
        # Risk tracking
        self.risk_violations = 0
        self.max_drawdown_experienced = 0
        
        # Update target network
        self.update_target_network()
        
    def update_target_network(self):
        """Update target network with current network weights"""
        self.target_network.load_state_dict(self.q_network.state_dict())
    
    def remember(self, state, action, reward, next_state, done):
        """Store experience in replay buffer"""
        self.memory.append(Experience(state, action, reward, next_state, done))
    
    def act(self, state, training=True):
        """Choose action using epsilon-greedy policy with risk consideration"""
        if training and random.random() < self.epsilon:
            return random.randrange(self.config.action_size)
        
        state_tensor = torch.FloatTensor(state).unsqueeze(0).to(self.device)
        
        with torch.no_grad():
            q_values, risk_score = self.q_network(state_tensor)
            
            # Risk-adjusted action selection
            if risk_score.item() > 0.8:  # High risk detected
                # Prefer conservative actions (closer to hold)
                middle_action = self.config.action_size // 2
                conservative_actions = [middle_action - 1, middle_action, middle_action + 1]
                conservative_actions = [a for a in conservative_actions if 0 <= a < self.config.action_size]
                
                conservative_q_values = q_values[0][conservative_actions]
                best_conservative_idx = conservative_q_values.argmax().item()
                return conservative_actions[best_conservative_idx]
            else:
                # Normal action selection
                return q_values.argmax().item()
    
    def replay(self):
        """Train the agent using experience replay"""
        if len(self.memory) < self.config.batch_size:
            return
        
        # Sample batch
        batch = random.sample(self.memory, self.config.batch_size)
        states = torch.FloatTensor([e.state for e in batch]).to(self.device)
        actions = torch.LongTensor([e.action for e in batch]).to(self.device)
        rewards = torch.FloatTensor([e.reward for e in batch]).to(self.device)
        next_states = torch.FloatTensor([e.next_state for e in batch]).to(self.device)
        dones = torch.BoolTensor([e.done for e in batch]).to(self.device)
        
        # Current Q values
        current_q_values, current_risk_scores = self.q_network(states)
        current_q_values = current_q_values.gather(1, actions.unsqueeze(1))
        
        # Next Q values from target network
        with torch.no_grad():
            next_q_values, next_risk_scores = self.target_network(next_states)
            max_next_q_values = next_q_values.max(1)[0]
            target_q_values = rewards + (self.config.gamma * max_next_q_values * ~dones)
        
        # Compute loss
        q_loss = F.mse_loss(current_q_values.squeeze(), target_q_values)
        
        # Risk regularization loss
        risk_target = torch.zeros_like(current_risk_scores)  # Target low risk
        risk_loss = F.mse_loss(current_risk_scores, risk_target)
        
        # Combined loss
        total_loss = q_loss + 0.1 * risk_loss
        
        # Optimize
        self.optimizer.zero_grad()
        total_loss.backward()
        torch.nn.utils.clip_grad_norm_(self.q_network.parameters(), 1.0)
        self.optimizer.step()
        
        # Update epsilon
        if self.epsilon > self.config.epsilon_min:
            self.epsilon *= self.config.epsilon_decay
        
        # Update target network
        self.steps_done += 1
        if self.steps_done % self.config.target_update_freq == 0:
            self.update_target_network()
    
    def train(self, env: RiskAwareTradingEnvironment, episodes: int = None):
        """Train the agent"""
        episodes = episodes or self.config.episodes
        
        for episode in range(episodes):
            state = env.reset()
            total_reward = 0
            total_risk = 0
            steps = 0
            
            while steps < self.config.max_steps_per_episode:
                action = self.act(state, training=True)
                next_state, reward, done, info = env.step(action)
                
                # Store experience
                self.remember(state, action, reward, next_state, done)
                
                # Train
                self.replay()
                
                # Update tracking
                total_reward += reward
                total_risk += info.get('risk_penalty', 0)
                state = next_state
                steps += 1
                
                if done:
                    break
            
            # Episode completed
            self.episode_rewards.append(total_reward)
            self.episode_risks.append(total_risk)
            
            # Track risk violations
            final_drawdown = info.get('drawdown', 0)
            if final_drawdown < -self.config.max_drawdown_threshold:
                self.risk_violations += 1
            
            self.max_drawdown_experienced = min(self.max_drawdown_experienced, final_drawdown)
            
            # Logging
            if episode % 100 == 0:
                avg_reward = np.mean(self.episode_rewards[-100:])
                avg_risk = np.mean(self.episode_risks[-100:])
                logger.info(f"Episode {episode}, Avg Reward: {avg_reward:.2f}, "
                          f"Avg Risk: {avg_risk:.2f}, Epsilon: {self.epsilon:.3f}")
    
    def save(self, filepath: str):
        """Save agent state"""
        torch.save({
            'q_network_state_dict': self.q_network.state_dict(),
            'target_network_state_dict': self.target_network.state_dict(),
            'optimizer_state_dict': self.optimizer.state_dict(),
            'config': self.config,
            'epsilon': self.epsilon,
            'steps_done': self.steps_done,
            'episode_rewards': self.episode_rewards,
            'episode_risks': self.episode_risks
        }, filepath)
    
    def load(self, filepath: str):
        """Load agent state"""
        checkpoint = torch.load(filepath, map_location=self.device)
        self.q_network.load_state_dict(checkpoint['q_network_state_dict'])
        self.target_network.load_state_dict(checkpoint['target_network_state_dict'])
        self.optimizer.load_state_dict(checkpoint['optimizer_state_dict'])
        self.epsilon = checkpoint['epsilon']
        self.steps_done = checkpoint['steps_done']
        self.episode_rewards = checkpoint['episode_rewards']
        self.episode_risks = checkpoint['episode_risks']


class PPOAgent:
    """Proximal Policy Optimization agent for continuous action spaces"""
    
    def __init__(self, config: RLConfig):
        self.config = config
        self.device = torch.device(config.device)
        
        # Actor-Critic networks
        self.actor = self._build_actor().to(self.device)
        self.critic = self._build_critic().to(self.device)
        
        self.actor_optimizer = optim.Adam(self.actor.parameters(), lr=config.learning_rate)
        self.critic_optimizer = optim.Adam(self.critic.parameters(), lr=config.learning_rate)
        
        # PPO parameters
        self.clip_epsilon = 0.2
        self.ppo_epochs = 10
        self.value_loss_coef = 0.5
        self.entropy_coef = 0.01
        
        # Experience storage
        self.states = []
        self.actions = []
        self.rewards = []
        self.log_probs = []
        self.values = []
        self.dones = []
        
    def _build_actor(self):
        """Build actor network for continuous actions"""
        return nn.Sequential(
            nn.Linear(self.config.state_size, 256),
            nn.ReLU(),
            nn.Linear(256, 128),
            nn.ReLU(),
            nn.Linear(128, 2)  # Mean and log_std for normal distribution
        )
    
    def _build_critic(self):
        """Build critic network"""
        return nn.Sequential(
            nn.Linear(self.config.state_size, 256),
            nn.ReLU(),
            nn.Linear(256, 128),
            nn.ReLU(),
            nn.Linear(128, 1)
        )
    
    def act(self, state):
        """Select action using current policy"""
        state_tensor = torch.FloatTensor(state).unsqueeze(0).to(self.device)
        
        with torch.no_grad():
            actor_output = self.actor(state_tensor)
            value = self.critic(state_tensor)
        
        mean, log_std = actor_output[0, 0], actor_output[0, 1]
        std = torch.exp(log_std.clamp(-20, 2))  # Clamp for stability
        
        dist = Normal(mean, std)
        action = dist.sample()
        log_prob = dist.log_prob(action)
        
        # Clip action to valid range
        action = torch.clamp(action, -1, 1)
        
        return action.item(), log_prob.item(), value.item()
    
    def store_transition(self, state, action, reward, log_prob, value, done):
        """Store transition for batch update"""
        self.states.append(state)
        self.actions.append(action)
        self.rewards.append(reward)
        self.log_probs.append(log_prob)
        self.values.append(value)
        self.dones.append(done)
    
    def update(self):
        """Update policy using PPO"""
        if len(self.states) == 0:
            return
        
        # Convert to tensors
        states = torch.FloatTensor(self.states).to(self.device)
        actions = torch.FloatTensor(self.actions).to(self.device)
        old_log_probs = torch.FloatTensor(self.log_probs).to(self.device)
        values = torch.FloatTensor(self.values).to(self.device)
        
        # Calculate returns and advantages
        returns = self._calculate_returns()
        advantages = returns - values
        advantages = (advantages - advantages.mean()) / (advantages.std() + 1e-8)
        
        # PPO update
        for _ in range(self.ppo_epochs):
            # Actor update
            actor_output = self.actor(states)
            means, log_stds = actor_output[:, 0], actor_output[:, 1]
            stds = torch.exp(log_stds.clamp(-20, 2))
            
            dist = Normal(means, stds)
            new_log_probs = dist.log_prob(actions)
            entropy = dist.entropy().mean()
            
            ratio = torch.exp(new_log_probs - old_log_probs)
            surr1 = ratio * advantages
            surr2 = torch.clamp(ratio, 1 - self.clip_epsilon, 1 + self.clip_epsilon) * advantages
            
            actor_loss = -torch.min(surr1, surr2).mean() - self.entropy_coef * entropy
            
            self.actor_optimizer.zero_grad()
            actor_loss.backward()
            self.actor_optimizer.step()
            
            # Critic update
            new_values = self.critic(states).squeeze()
            value_loss = F.mse_loss(new_values, returns)
            
            self.critic_optimizer.zero_grad()
            value_loss.backward()
            self.critic_optimizer.step()
        
        # Clear stored transitions
        self.clear_memory()
    
    def _calculate_returns(self):
        """Calculate discounted returns"""
        returns = []
        discounted_sum = 0
        
        for reward, done in zip(reversed(self.rewards), reversed(self.dones)):
            if done:
                discounted_sum = 0
            discounted_sum = reward + self.config.gamma * discounted_sum
            returns.insert(0, discounted_sum)
        
        return torch.FloatTensor(returns).to(self.device)
    
    def clear_memory(self):
        """Clear stored transitions"""
        self.states.clear()
        self.actions.clear()
        self.rewards.clear()
        self.log_probs.clear()
        self.values.clear()
        self.dones.clear()


class RLPortfolioManager:
    """Portfolio manager using reinforcement learning with risk integration"""
    
    def __init__(self, config: RLConfig, risk_manager=None):
        self.config = config
        self.risk_manager = risk_manager
        self.agents = {}
        self.performance_metrics = {}
        
    def add_agent(self, name: str, agent_type: str = "dqn"):
        """Add RL agent for specific asset or strategy"""
        if agent_type.lower() == "dqn":
            self.agents[name] = RiskAwareDQNAgent(self.config)
        elif agent_type.lower() == "ppo":
            self.agents[name] = PPOAgent(self.config)
        else:
            raise ValueError(f"Unknown agent type: {agent_type}")
    
    def train_agent(self, agent_name: str, data: pd.DataFrame, 
                   sentiment_data=None, fundamental_data=None):
        """Train specific agent"""
        if agent_name not in self.agents:
            raise ValueError(f"Agent {agent_name} not found")
        
        # Create environment
        env = RiskAwareTradingEnvironment(
            data, self.config, self.risk_manager, 
            sentiment_data, fundamental_data
        )
        
        # Train agent
        agent = self.agents[agent_name]
        if isinstance(agent, RiskAwareDQNAgent):
            agent.train(env)
        elif isinstance(agent, PPOAgent):
            self._train_ppo_agent(agent, env)
        
        # Store performance metrics
        self.performance_metrics[agent_name] = {
            'episode_rewards': agent.episode_rewards if hasattr(agent, 'episode_rewards') else [],
            'risk_violations': getattr(agent, 'risk_violations', 0),
            'max_drawdown': getattr(agent, 'max_drawdown_experienced', 0)
        }
    
    def _train_ppo_agent(self, agent: PPOAgent, env: RiskAwareTradingEnvironment):
        """Train PPO agent"""
        for episode in range(self.config.episodes):
            state = env.reset()
            episode_reward = 0
            
            for step in range(self.config.max_steps_per_episode):
                action, log_prob, value = agent.act(state)
                
                # Convert continuous action to discrete for environment
                discrete_action = int((action + 1) * (self.config.action_size - 1) / 2)
                discrete_action = np.clip(discrete_action, 0, self.config.action_size - 1)
                
                next_state, reward, done, info = env.step(discrete_action)
                
                agent.store_transition(state, action, reward, log_prob, value, done)
                
                state = next_state
                episode_reward += reward
                
                if done:
                    break
            
            # Update agent
            agent.update()
            
            if episode % 100 == 0:
                logger.info(f"PPO Episode {episode}, Reward: {episode_reward:.2f}")
    
    def get_portfolio_allocation(self, states: Dict[str, np.ndarray]) -> Dict[str, float]:
        """Get portfolio allocation from trained agents"""
        allocations = {}
        
        for agent_name, state in states.items():
            if agent_name in self.agents:
                agent = self.agents[agent_name]
                
                if isinstance(agent, RiskAwareDQNAgent):
                    action = agent.act(state, training=False)
                    # Convert discrete action to allocation
                    action_map = np.linspace(-1, 1, self.config.action_size)
                    allocation = action_map[action]
                elif isinstance(agent, PPOAgent):
                    allocation, _, _ = agent.act(state)
                else:
                    allocation = 0.0
                
                allocations[agent_name] = allocation
        
        # Normalize allocations
        total_abs_allocation = sum(abs(alloc) for alloc in allocations.values())
        if total_abs_allocation > 1.0:
            for name in allocations:
                allocations[name] /= total_abs_allocation
        
        return allocations
    
    def save_agents(self, directory: str):
        """Save all trained agents"""
        import os
        os.makedirs(directory, exist_ok=True)
        
        for name, agent in self.agents.items():
            filepath = os.path.join(directory, f"{name}_agent.pth")
            if hasattr(agent, 'save'):
                agent.save(filepath)
    
    def load_agents(self, directory: str):
        """Load trained agents"""
        import os
        
        for name in self.agents:
            filepath = os.path.join(directory, f"{name}_agent.pth")
            if os.path.exists(filepath) and hasattr(self.agents[name], 'load'):
                self.agents[name].load(filepath)