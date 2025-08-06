# backtest_genie/ml/deep_learning.py

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader
from sklearn.preprocessing import MinMaxScaler, StandardScaler
from sklearn.metrics import mean_squared_error, mean_absolute_error
from typing import Dict, List, Optional, Tuple, Union, Any
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
import pickle
import json
from pathlib import Path
import warnings
warnings.filterwarnings('ignore')

logger = logging.getLogger(__name__)


@dataclass
class ModelConfig:
    """Configuration for deep learning models"""
    sequence_length: int = 60
    prediction_horizon: int = 1
    hidden_size: int = 128
    num_layers: int = 2
    dropout: float = 0.2
    learning_rate: float = 0.001
    batch_size: int = 32
    epochs: int = 100
    early_stopping_patience: int = 10
    validation_split: float = 0.2
    device: str = "cuda" if torch.cuda.is_available() else "cpu"


class TimeSeriesDataset(Dataset):
    """PyTorch dataset for time series data"""
    
    def __init__(self, sequences: np.ndarray, targets: np.ndarray):
        self.sequences = torch.FloatTensor(sequences)
        self.targets = torch.FloatTensor(targets)
    
    def __len__(self):
        return len(self.sequences)
    
    def __getitem__(self, idx):
        return self.sequences[idx], self.targets[idx]


class LSTMModel(nn.Module):
    """LSTM model for price prediction"""
    
    def __init__(self, input_size: int, hidden_size: int, num_layers: int,
                 output_size: int, dropout: float = 0.2):
        super(LSTMModel, self).__init__()
        
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            dropout=dropout if num_layers > 1 else 0,
            batch_first=True
        )
        
        self.dropout = nn.Dropout(dropout)
        self.fc = nn.Linear(hidden_size, output_size)
    
    def forward(self, x):
        batch_size = x.size(0)
        
        # Initialize hidden state
        h0 = torch.zeros(self.num_layers, batch_size, self.hidden_size).to(x.device)
        c0 = torch.zeros(self.num_layers, batch_size, self.hidden_size).to(x.device)
        
        # LSTM forward pass
        lstm_out, _ = self.lstm(x, (h0, c0))
        
        # Take the last output
        last_output = lstm_out[:, -1, :]
        
        # Apply dropout and final linear layer
        output = self.dropout(last_output)
        output = self.fc(output)
        
        return output


class GRUModel(nn.Module):
    """GRU model for price prediction"""
    
    def __init__(self, input_size: int, hidden_size: int, num_layers: int,
                 output_size: int, dropout: float = 0.2):
        super(GRUModel, self).__init__()
        
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        
        self.gru = nn.GRU(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            dropout=dropout if num_layers > 1 else 0,
            batch_first=True
        )
        
        self.dropout = nn.Dropout(dropout)
        self.fc = nn.Linear(hidden_size, output_size)
    
    def forward(self, x):
        batch_size = x.size(0)
        
        # Initialize hidden state
        h0 = torch.zeros(self.num_layers, batch_size, self.hidden_size).to(x.device)
        
        # GRU forward pass
        gru_out, _ = self.gru(x, h0)
        
        # Take the last output
        last_output = gru_out[:, -1, :]
        
        # Apply dropout and final linear layer
        output = self.dropout(last_output)
        output = self.fc(output)
        
        return output


class TransformerModel(nn.Module):
    """Transformer model for price prediction"""
    
    def __init__(self, input_size: int, d_model: int, nhead: int, num_layers: int,
                 output_size: int, dropout: float = 0.2):
        super(TransformerModel, self).__init__()
        
        self.d_model = d_model
        self.input_projection = nn.Linear(input_size, d_model)
        
        # Positional encoding
        self.pos_encoding = self._generate_positional_encoding(1000, d_model)
        
        # Transformer encoder
        encoder_layer = nn.TransformerEncoderLayer(
            d_model=d_model,
            nhead=nhead,
            dropout=dropout,
            batch_first=True
        )
        self.transformer = nn.TransformerEncoder(encoder_layer, num_layers)
        
        self.dropout = nn.Dropout(dropout)
        self.fc = nn.Linear(d_model, output_size)
    
    def _generate_positional_encoding(self, max_len: int, d_model: int):
        """Generate positional encoding for transformer"""
        pe = torch.zeros(max_len, d_model)
        position = torch.arange(0, max_len, dtype=torch.float).unsqueeze(1)
        
        div_term = torch.exp(torch.arange(0, d_model, 2).float() * 
                           (-np.log(10000.0) / d_model))
        
        pe[:, 0::2] = torch.sin(position * div_term)
        pe[:, 1::2] = torch.cos(position * div_term)
        
        return pe.unsqueeze(0)
    
    def forward(self, x):
        batch_size, seq_len, _ = x.size()
        
        # Project input to d_model dimensions
        x = self.input_projection(x)
        
        # Add positional encoding
        pos_encoding = self.pos_encoding[:, :seq_len, :].to(x.device)
        x = x + pos_encoding
        
        # Transformer forward pass
        transformer_out = self.transformer(x)
        
        # Take the last output (or could use attention pooling)
        last_output = transformer_out[:, -1, :]
        
        # Apply dropout and final linear layer
        output = self.dropout(last_output)
        output = self.fc(output)
        
        return output


class BasePredictor:
    """Base class for deep learning predictors"""
    
    def __init__(self, config: ModelConfig):
        self.config = config
        self.model = None
        self.scaler = StandardScaler()
        self.device = torch.device(config.device)
        self.training_history = []
        self.is_trained = False
    
    def _prepare_data(self, data: pd.DataFrame, target_column: str = 'Close') -> Tuple[np.ndarray, np.ndarray]:
        """Prepare data for training"""
        
        # Scale the data
        scaled_data = self.scaler.fit_transform(data.values)
        
        # Create sequences
        sequences = []
        targets = []
        
        for i in range(self.config.sequence_length, len(scaled_data) - self.config.prediction_horizon + 1):
            # Input sequence
            seq = scaled_data[i - self.config.sequence_length:i]
            sequences.append(seq)
            
            # Target (future price)
            target_idx = data.columns.get_loc(target_column)
            target = scaled_data[i + self.config.prediction_horizon - 1, target_idx]
            targets.append(target)
        
        return np.array(sequences), np.array(targets)
    
    def _create_data_loaders(self, sequences: np.ndarray, targets: np.ndarray) -> Tuple[DataLoader, DataLoader]:
        """Create training and validation data loaders"""
        
        # Split data
        split_idx = int(len(sequences) * (1 - self.config.validation_split))
        
        train_sequences = sequences[:split_idx]
        train_targets = targets[:split_idx]
        val_sequences = sequences[split_idx:]
        val_targets = targets[split_idx:]
        
        # Create datasets
        train_dataset = TimeSeriesDataset(train_sequences, train_targets)
        val_dataset = TimeSeriesDataset(val_sequences, val_targets)
        
        # Create data loaders
        train_loader = DataLoader(
            train_dataset,
            batch_size=self.config.batch_size,
            shuffle=True,
            drop_last=True
        )
        
        val_loader = DataLoader(
            val_dataset,
            batch_size=self.config.batch_size,
            shuffle=False,
            drop_last=False
        )
        
        return train_loader, val_loader
    
    def train(self, data: pd.DataFrame, target_column: str = 'Close') -> Dict[str, Any]:
        """Train the model"""
        
        logger.info(f"Training {self.__class__.__name__} model...")
        
        # Prepare data
        sequences, targets = self._prepare_data(data, target_column)
        train_loader, val_loader = self._create_data_loaders(sequences, targets)
        
        # Initialize model
        input_size = sequences.shape[2]
        output_size = 1
        self.model = self._create_model(input_size, output_size)
        self.model.to(self.device)
        
        # Loss function and optimizer
        criterion = nn.MSELoss()
        optimizer = optim.Adam(self.model.parameters(), lr=self.config.learning_rate)
        scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, patience=5, factor=0.5)
        
        # Training loop
        best_val_loss = float('inf')
        patience_counter = 0
        
        for epoch in range(self.config.epochs):
            # Training phase
            self.model.train()
            train_loss = 0.0
            
            for batch_sequences, batch_targets in train_loader:
                batch_sequences = batch_sequences.to(self.device)
                batch_targets = batch_targets.to(self.device)
                
                optimizer.zero_grad()
                outputs = self.model(batch_sequences)
                loss = criterion(outputs.squeeze(), batch_targets)
                loss.backward()
                
                # Gradient clipping
                torch.nn.utils.clip_grad_norm_(self.model.parameters(), max_norm=1.0)
                
                optimizer.step()
                train_loss += loss.item()
            
            # Validation phase
            self.model.eval()
            val_loss = 0.0
            
            with torch.no_grad():
                for batch_sequences, batch_targets in val_loader:
                    batch_sequences = batch_sequences.to(self.device)
                    batch_targets = batch_targets.to(self.device)
                    
                    outputs = self.model(batch_sequences)
                    loss = criterion(outputs.squeeze(), batch_targets)
                    val_loss += loss.item()
            
            # Calculate average losses
            avg_train_loss = train_loss / len(train_loader)
            avg_val_loss = val_loss / len(val_loader)
            
            # Learning rate scheduling
            scheduler.step(avg_val_loss)
            
            # Early stopping
            if avg_val_loss < best_val_loss:
                best_val_loss = avg_val_loss
                patience_counter = 0
                # Save best model
                torch.save(self.model.state_dict(), 'best_model.pth')
            else:
                patience_counter += 1
            
            # Log progress
            if epoch % 10 == 0:
                logger.info(f"Epoch {epoch}: Train Loss = {avg_train_loss:.6f}, Val Loss = {avg_val_loss:.6f}")
            
            # Store training history
            self.training_history.append({
                'epoch': epoch,
                'train_loss': avg_train_loss,
                'val_loss': avg_val_loss,
                'lr': optimizer.param_groups[0]['lr']
            })
            
            # Early stopping
            if patience_counter >= self.config.early_stopping_patience:
                logger.info(f"Early stopping at epoch {epoch}")
                break
        
        # Load best model
        self.model.load_state_dict(torch.load('best_model.pth'))
        self.is_trained = True
        
        logger.info(f"Training completed. Best validation loss: {best_val_loss:.6f}")
        
        return {
            'best_val_loss': best_val_loss,
            'epochs_trained': len(self.training_history),
            'final_lr': optimizer.param_groups[0]['lr']
        }
    
    def predict(self, data: pd.DataFrame, steps_ahead: int = 1) -> np.ndarray:
        """Make predictions"""
        
        if not self.is_trained:
            raise ValueError("Model must be trained before making predictions")
        
        self.model.eval()
        
        # Prepare input data
        scaled_data = self.scaler.transform(data.values)
        
        # Take the last sequence_length points
        input_sequence = scaled_data[-self.config.sequence_length:]
        input_tensor = torch.FloatTensor(input_sequence).unsqueeze(0).to(self.device)
        
        predictions = []
        
        with torch.no_grad():
            for _ in range(steps_ahead):
                # Make prediction
                output = self.model(input_tensor)
                prediction = output.cpu().numpy()[0, 0]
                predictions.append(prediction)
                
                # Update input sequence for multi-step prediction
                if steps_ahead > 1:
                    # Create new input with prediction
                    new_point = np.zeros(scaled_data.shape[1])
                    new_point[0] = prediction  # Assuming first column is target
                    
                    # Shift sequence and add new point
                    new_sequence = np.vstack([input_sequence[1:], new_point])
                    input_sequence = new_sequence
                    input_tensor = torch.FloatTensor(new_sequence).unsqueeze(0).to(self.device)
        
        return np.array(predictions)
    
    def evaluate(self, data: pd.DataFrame, target_column: str = 'Close') -> Dict[str, float]:
        """Evaluate model performance"""
        
        if not self.is_trained:
            raise ValueError("Model must be trained before evaluation")
        
        # Prepare test data
        sequences, targets = self._prepare_data(data, target_column)
        
        # Make predictions
        self.model.eval()
        predictions = []
        
        with torch.no_grad():
            for i in range(len(sequences)):
                input_tensor = torch.FloatTensor(sequences[i]).unsqueeze(0).to(self.device)
                output = self.model(input_tensor)
                predictions.append(output.cpu().numpy()[0, 0])
        
        predictions = np.array(predictions)
        
        # Calculate metrics
        mse = mean_squared_error(targets, predictions)
        mae = mean_absolute_error(targets, predictions)
        rmse = np.sqrt(mse)
        
        # Directional accuracy
        actual_direction = np.sign(np.diff(targets))
        predicted_direction = np.sign(np.diff(predictions))
        directional_accuracy = np.mean(actual_direction == predicted_direction)
        
        return {
            'mse': mse,
            'mae': mae,
            'rmse': rmse,
            'directional_accuracy': directional_accuracy
        }
    
    def save_model(self, filepath: str):
        """Save trained model"""
        
        if not self.is_trained:
            raise ValueError("No trained model to save")
        
        model_data = {
            'model_state_dict': self.model.state_dict(),
            'config': self.config.__dict__,
            'scaler': self.scaler,
            'training_history': self.training_history,
            'model_type': self.__class__.__name__
        }
        
        torch.save(model_data, filepath)
        logger.info(f"Model saved to {filepath}")
    
    def load_model(self, filepath: str):
        """Load trained model"""
        
        model_data = torch.load(filepath, map_location=self.device)
        
        # Restore configuration
        self.config = ModelConfig(**model_data['config'])
        self.scaler = model_data['scaler']
        self.training_history = model_data['training_history']
        
        # Recreate and load model
        # This needs to be implemented in subclasses
        self._load_model_architecture(model_data)
        
        self.is_trained = True
        logger.info(f"Model loaded from {filepath}")
    
    def _create_model(self, input_size: int, output_size: int) -> nn.Module:
        """Create model architecture - to be implemented by subclasses"""
        raise NotImplementedError
    
    def _load_model_architecture(self, model_data: Dict):
        """Load model architecture - to be implemented by subclasses"""
        raise NotImplementedError


class LSTMPredictor(BasePredictor):
    """LSTM-based price predictor"""
    
    def _create_model(self, input_size: int, output_size: int) -> nn.Module:
        return LSTMModel(
            input_size=input_size,
            hidden_size=self.config.hidden_size,
            num_layers=self.config.num_layers,
            output_size=output_size,
            dropout=self.config.dropout
        )
    
    def _load_model_architecture(self, model_data: Dict):
        # Infer input size from scaler
        input_size = len(self.scaler.scale_)
        output_size = 1
        
        self.model = self._create_model(input_size, output_size)
        self.model.load_state_dict(model_data['model_state_dict'])
        self.model.to(self.device)


class GRUPredictor(BasePredictor):
    """GRU-based price predictor"""
    
    def _create_model(self, input_size: int, output_size: int) -> nn.Module:
        return GRUModel(
            input_size=input_size,
            hidden_size=self.config.hidden_size,
            num_layers=self.config.num_layers,
            output_size=output_size,
            dropout=self.config.dropout
        )
    
    def _load_model_architecture(self, model_data: Dict):
        input_size = len(self.scaler.scale_)
        output_size = 1
        
        self.model = self._create_model(input_size, output_size)
        self.model.load_state_dict(model_data['model_state_dict'])
        self.model.to(self.device)


class TransformerPredictor(BasePredictor):
    """Transformer-based price predictor"""
    
    def __init__(self, config: ModelConfig, nhead: int = 8):
        super().__init__(config)
        self.nhead = nhead
    
    def _create_model(self, input_size: int, output_size: int) -> nn.Module:
        return TransformerModel(
            input_size=input_size,
            d_model=self.config.hidden_size,
            nhead=self.nhead,
            num_layers=self.config.num_layers,
            output_size=output_size,
            dropout=self.config.dropout
        )
    
    def _load_model_architecture(self, model_data: Dict):
        input_size = len(self.scaler.scale_)
        output_size = 1
        
        self.model = self._create_model(input_size, output_size)
        self.model.load_state_dict(model_data['model_state_dict'])
        self.model.to(self.device)


class MultiAssetPredictor:
    """Multi-asset prediction using ensemble of models"""
    
    def __init__(self, config: ModelConfig):
        self.config = config
        self.models = {}
        self.ensemble_weights = {}
    
    def add_model(self, name: str, model: BasePredictor, weight: float = 1.0):
        """Add model to ensemble"""
        self.models[name] = model
        self.ensemble_weights[name] = weight
    
    def train_ensemble(self, data_dict: Dict[str, pd.DataFrame], 
                      target_column: str = 'Close') -> Dict[str, Any]:
        """Train all models in ensemble"""
        
        results = {}
        
        for name, model in self.models.items():
            logger.info(f"Training {name} model...")
            
            # Combine all asset data for training
            combined_data = pd.concat(data_dict.values(), axis=1)
            
            try:
                result = model.train(combined_data, target_column)
                results[name] = result
                logger.info(f"{name} training completed successfully")
                
            except Exception as e:
                logger.error(f"Failed to train {name}: {e}")
                results[name] = {'error': str(e)}
        
        return results
    
    def predict_ensemble(self, data_dict: Dict[str, pd.DataFrame],
                        steps_ahead: int = 1) -> Dict[str, np.ndarray]:
        """Make ensemble predictions"""
        
        predictions = {}
        
        for name, model in self.models.items():
            if not model.is_trained:
                logger.warning(f"Model {name} is not trained, skipping...")
                continue
            
            try:
                # Combine data for prediction
                combined_data = pd.concat(data_dict.values(), axis=1)
                pred = model.predict(combined_data, steps_ahead)
                predictions[name] = pred
                
            except Exception as e:
                logger.error(f"Prediction failed for {name}: {e}")
        
        # Weighted ensemble
        if predictions:
            ensemble_pred = np.zeros_like(list(predictions.values())[0])
            total_weight = 0
            
            for name, pred in predictions.items():
                weight = self.ensemble_weights.get(name, 1.0)
                ensemble_pred += weight * pred
                total_weight += weight
            
            if total_weight > 0:
                ensemble_pred /= total_weight
                predictions['ensemble'] = ensemble_pred
        
        return predictions

clas
s WaveNetModel(nn.Module):
    """WaveNet architecture for time series prediction"""
    
    def __init__(self, input_size: int, residual_channels: int = 32, 
                 dilation_channels: int = 32, skip_channels: int = 256,
                 output_size: int = 1, num_blocks: int = 4, num_layers: int = 10):
        super(WaveNetModel, self).__init__()
        
        self.input_size = input_size
        self.residual_channels = residual_channels
        self.skip_channels = skip_channels
        
        # Input projection
        self.start_conv = nn.Conv1d(input_size, residual_channels, kernel_size=1)
        
        # Dilated convolution blocks
        self.dilated_convs = nn.ModuleList()
        self.residual_convs = nn.ModuleList()
        self.skip_convs = nn.ModuleList()
        self.gate_convs = nn.ModuleList()
        self.filter_convs = nn.ModuleList()
        
        receptive_field = 1
        for block in range(num_blocks):
            for layer in range(num_layers):
                dilation = 2 ** layer
                receptive_field += dilation
                
                # Dilated convolutions
                self.filter_convs.append(
                    nn.Conv1d(residual_channels, dilation_channels, 
                             kernel_size=2, dilation=dilation, padding=dilation)
                )
                self.gate_convs.append(
                    nn.Conv1d(residual_channels, dilation_channels,
                             kernel_size=2, dilation=dilation, padding=dilation)
                )
                
                # Residual and skip connections
                self.residual_convs.append(
                    nn.Conv1d(dilation_channels, residual_channels, kernel_size=1)
                )
                self.skip_convs.append(
                    nn.Conv1d(dilation_channels, skip_channels, kernel_size=1)
                )
        
        # Output layers
        self.end_conv1 = nn.Conv1d(skip_channels, skip_channels, kernel_size=1)
        self.end_conv2 = nn.Conv1d(skip_channels, output_size, kernel_size=1)
        
        self.receptive_field = receptive_field
    
    def forward(self, x):
        # x shape: (batch_size, sequence_length, input_size)
        # Convert to (batch_size, input_size, sequence_length) for conv1d
        x = x.transpose(1, 2)
        
        # Start convolution
        x = self.start_conv(x)
        
        # Skip connections accumulator
        skip_connections = []
        
        # Dilated convolution blocks
        for i in range(len(self.filter_convs)):
            # Gated activation
            filter_out = torch.tanh(self.filter_convs[i](x))
            gate_out = torch.sigmoid(self.gate_convs[i](x))
            gated = filter_out * gate_out
            
            # Residual connection
            residual = self.residual_convs[i](gated)
            x = x + residual
            
            # Skip connection
            skip = self.skip_convs[i](gated)
            skip_connections.append(skip)
        
        # Combine skip connections
        skip_sum = torch.stack(skip_connections, dim=0).sum(dim=0)
        
        # Output layers
        out = torch.relu(skip_sum)
        out = torch.relu(self.end_conv1(out))
        out = self.end_conv2(out)
        
        # Take the last timestep
        out = out[:, :, -1]  # (batch_size, output_size)
        
        return out


class AttentionLSTM(nn.Module):
    """LSTM with attention mechanism"""
    
    def __init__(self, input_size: int, hidden_size: int, num_layers: int,
                 output_size: int, dropout: float = 0.2):
        super(AttentionLSTM, self).__init__()
        
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        
        # LSTM layers
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            dropout=dropout if num_layers > 1 else 0,
            batch_first=True
        )
        
        # Attention mechanism
        self.attention = nn.MultiheadAttention(
            embed_dim=hidden_size,
            num_heads=8,
            dropout=dropout,
            batch_first=True
        )
        
        # Output layers
        self.dropout = nn.Dropout(dropout)
        self.fc = nn.Linear(hidden_size, output_size)
        
        # Layer normalization
        self.layer_norm = nn.LayerNorm(hidden_size)
    
    def forward(self, x):
        batch_size = x.size(0)
        
        # Initialize hidden state
        h0 = torch.zeros(self.num_layers, batch_size, self.hidden_size).to(x.device)
        c0 = torch.zeros(self.num_layers, batch_size, self.hidden_size).to(x.device)
        
        # LSTM forward pass
        lstm_out, _ = self.lstm(x, (h0, c0))
        
        # Apply attention
        attended_out, attention_weights = self.attention(lstm_out, lstm_out, lstm_out)
        
        # Residual connection and layer norm
        attended_out = self.layer_norm(attended_out + lstm_out)
        
        # Take the last output
        last_output = attended_out[:, -1, :]
        
        # Apply dropout and final linear layer
        output = self.dropout(last_output)
        output = self.fc(output)
        
        return output


class CNNLSTMModel(nn.Module):
    """CNN-LSTM hybrid model for feature extraction and sequence modeling"""
    
    def __init__(self, input_size: int, cnn_filters: int = 64, 
                 lstm_hidden: int = 128, lstm_layers: int = 2,
                 output_size: int = 1, dropout: float = 0.2):
        super(CNNLSTMModel, self).__init__()
        
        # CNN layers for feature extraction
        self.conv1 = nn.Conv1d(input_size, cnn_filters, kernel_size=3, padding=1)
        self.conv2 = nn.Conv1d(cnn_filters, cnn_filters, kernel_size=3, padding=1)
        self.conv3 = nn.Conv1d(cnn_filters, cnn_filters, kernel_size=3, padding=1)
        
        self.pool = nn.MaxPool1d(kernel_size=2, stride=1, padding=1)
        self.dropout_cnn = nn.Dropout(dropout)
        
        # LSTM layers
        self.lstm = nn.LSTM(
            input_size=cnn_filters,
            hidden_size=lstm_hidden,
            num_layers=lstm_layers,
            dropout=dropout if lstm_layers > 1 else 0,
            batch_first=True
        )
        
        # Output layers
        self.dropout_lstm = nn.Dropout(dropout)
        self.fc = nn.Linear(lstm_hidden, output_size)
    
    def forward(self, x):
        batch_size, seq_len, input_size = x.size()
        
        # Reshape for CNN: (batch_size, input_size, seq_len)
        x = x.transpose(1, 2)
        
        # CNN feature extraction
        x = torch.relu(self.conv1(x))
        x = self.pool(x)
        x = self.dropout_cnn(x)
        
        x = torch.relu(self.conv2(x))
        x = self.pool(x)
        x = self.dropout_cnn(x)
        
        x = torch.relu(self.conv3(x))
        x = self.dropout_cnn(x)
        
        # Reshape back for LSTM: (batch_size, seq_len, features)
        x = x.transpose(1, 2)
        
        # LSTM processing
        lstm_out, _ = self.lstm(x)
        
        # Take the last output
        last_output = lstm_out[:, -1, :]
        
        # Final prediction
        output = self.dropout_lstm(last_output)
        output = self.fc(output)
        
        return output


class RiskAwarePredictor(BasePredictor):
    """Risk-aware predictor that incorporates risk metrics into predictions"""
    
    def __init__(self, config: ModelConfig, risk_weight: float = 0.1):
        super().__init__(config)
        self.risk_weight = risk_weight
        self.risk_scaler = StandardScaler()
    
    def _prepare_data_with_risk(self, data: pd.DataFrame, target_column: str = 'Close') -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Prepare data including risk features"""
        
        # Calculate risk features
        returns = data[target_column].pct_change().fillna(0)
        
        # Rolling volatility
        volatility = returns.rolling(window=20).std().fillna(0)
        
        # Rolling VaR (5th percentile)
        var_5 = returns.rolling(window=20).quantile(0.05).fillna(0)
        
        # Maximum drawdown
        cumulative = (1 + returns).cumprod()
        running_max = cumulative.expanding().max()
        drawdown = (cumulative - running_max) / running_max
        max_drawdown = drawdown.rolling(window=20).min().fillna(0)
        
        # Sharpe ratio approximation
        sharpe = returns.rolling(window=20).mean() / returns.rolling(window=20).std()
        sharpe = sharpe.fillna(0)
        
        # Risk features
        risk_features = pd.DataFrame({
            'volatility': volatility,
            'var_5': var_5,
            'max_drawdown': max_drawdown,
            'sharpe': sharpe
        })
        
        # Combine price and risk features
        combined_data = pd.concat([data, risk_features], axis=1)
        
        # Scale the data
        scaled_data = self.scaler.fit_transform(combined_data.values)
        
        # Scale risk features separately for risk loss calculation
        risk_scaled = self.risk_scaler.fit_transform(risk_features.values)
        
        # Create sequences
        sequences = []
        targets = []
        risk_targets = []
        
        for i in range(self.config.sequence_length, len(scaled_data) - self.config.prediction_horizon + 1):
            # Input sequence
            seq = scaled_data[i - self.config.sequence_length:i]
            sequences.append(seq)
            
            # Price target
            target_idx = data.columns.get_loc(target_column)
            target = scaled_data[i + self.config.prediction_horizon - 1, target_idx]
            targets.append(target)
            
            # Risk target (future volatility)
            risk_target = risk_scaled[i + self.config.prediction_horizon - 1, 0]  # volatility
            risk_targets.append(risk_target)
        
        return np.array(sequences), np.array(targets), np.array(risk_targets)
    
    def _create_model(self, input_size: int, output_size: int) -> nn.Module:
        """Create risk-aware model with dual outputs"""
        
        class RiskAwareModel(nn.Module):
            def __init__(self, input_size, hidden_size, num_layers, dropout):
                super().__init__()
                
                # Shared LSTM backbone
                self.lstm = nn.LSTM(
                    input_size=input_size,
                    hidden_size=hidden_size,
                    num_layers=num_layers,
                    dropout=dropout if num_layers > 1 else 0,
                    batch_first=True
                )
                
                # Price prediction head
                self.price_head = nn.Sequential(
                    nn.Dropout(dropout),
                    nn.Linear(hidden_size, hidden_size // 2),
                    nn.ReLU(),
                    nn.Linear(hidden_size // 2, 1)
                )
                
                # Risk prediction head
                self.risk_head = nn.Sequential(
                    nn.Dropout(dropout),
                    nn.Linear(hidden_size, hidden_size // 2),
                    nn.ReLU(),
                    nn.Linear(hidden_size // 2, 1)
                )
            
            def forward(self, x):
                batch_size = x.size(0)
                
                # LSTM forward pass
                lstm_out, _ = self.lstm(x)
                last_output = lstm_out[:, -1, :]
                
                # Dual outputs
                price_pred = self.price_head(last_output)
                risk_pred = self.risk_head(last_output)
                
                return price_pred, risk_pred
        
        return RiskAwareModel(
            input_size=input_size,
            hidden_size=self.config.hidden_size,
            num_layers=self.config.num_layers,
            dropout=self.config.dropout
        )
    
    def train(self, data: pd.DataFrame, target_column: str = 'Close') -> Dict[str, Any]:
        """Train risk-aware model"""
        
        logger.info("Training risk-aware model...")
        
        # Prepare data with risk features
        sequences, price_targets, risk_targets = self._prepare_data_with_risk(data, target_column)
        
        # Create data loaders
        train_loader, val_loader = self._create_risk_aware_loaders(sequences, price_targets, risk_targets)
        
        # Initialize model
        input_size = sequences.shape[2]
        self.model = self._create_model(input_size, 1)
        self.model.to(self.device)
        
        # Loss functions and optimizer
        price_criterion = nn.MSELoss()
        risk_criterion = nn.MSELoss()
        optimizer = optim.Adam(self.model.parameters(), lr=self.config.learning_rate)
        scheduler = optim.lr_scheduler.ReduceLROnPlateau(optimizer, patience=5, factor=0.5)
        
        # Training loop
        best_val_loss = float('inf')
        patience_counter = 0
        
        for epoch in range(self.config.epochs):
            # Training phase
            self.model.train()
            train_price_loss = 0.0
            train_risk_loss = 0.0
            
            for batch_sequences, batch_price_targets, batch_risk_targets in train_loader:
                batch_sequences = batch_sequences.to(self.device)
                batch_price_targets = batch_price_targets.to(self.device)
                batch_risk_targets = batch_risk_targets.to(self.device)
                
                optimizer.zero_grad()
                
                price_outputs, risk_outputs = self.model(batch_sequences)
                
                price_loss = price_criterion(price_outputs.squeeze(), batch_price_targets)
                risk_loss = risk_criterion(risk_outputs.squeeze(), batch_risk_targets)
                
                # Combined loss
                total_loss = price_loss + self.risk_weight * risk_loss
                
                total_loss.backward()
                torch.nn.utils.clip_grad_norm_(self.model.parameters(), max_norm=1.0)
                optimizer.step()
                
                train_price_loss += price_loss.item()
                train_risk_loss += risk_loss.item()
            
            # Validation phase
            self.model.eval()
            val_price_loss = 0.0
            val_risk_loss = 0.0
            
            with torch.no_grad():
                for batch_sequences, batch_price_targets, batch_risk_targets in val_loader:
                    batch_sequences = batch_sequences.to(self.device)
                    batch_price_targets = batch_price_targets.to(self.device)
                    batch_risk_targets = batch_risk_targets.to(self.device)
                    
                    price_outputs, risk_outputs = self.model(batch_sequences)
                    
                    price_loss = price_criterion(price_outputs.squeeze(), batch_price_targets)
                    risk_loss = risk_criterion(risk_outputs.squeeze(), batch_risk_targets)
                    
                    val_price_loss += price_loss.item()
                    val_risk_loss += risk_loss.item()
            
            # Calculate average losses
            avg_train_price_loss = train_price_loss / len(train_loader)
            avg_train_risk_loss = train_risk_loss / len(train_loader)
            avg_val_price_loss = val_price_loss / len(val_loader)
            avg_val_risk_loss = val_risk_loss / len(val_loader)
            
            total_val_loss = avg_val_price_loss + self.risk_weight * avg_val_risk_loss
            
            # Learning rate scheduling
            scheduler.step(total_val_loss)
            
            # Early stopping
            if total_val_loss < best_val_loss:
                best_val_loss = total_val_loss
                patience_counter = 0
                torch.save(self.model.state_dict(), 'best_risk_aware_model.pth')
            else:
                patience_counter += 1
            
            # Log progress
            if epoch % 10 == 0:
                logger.info(f"Epoch {epoch}: Price Loss = {avg_train_price_loss:.6f}, "
                          f"Risk Loss = {avg_train_risk_loss:.6f}, "
                          f"Val Total Loss = {total_val_loss:.6f}")
            
            # Store training history
            self.training_history.append({
                'epoch': epoch,
                'train_price_loss': avg_train_price_loss,
                'train_risk_loss': avg_train_risk_loss,
                'val_price_loss': avg_val_price_loss,
                'val_risk_loss': avg_val_risk_loss,
                'val_total_loss': total_val_loss,
                'lr': optimizer.param_groups[0]['lr']
            })
            
            # Early stopping
            if patience_counter >= self.config.early_stopping_patience:
                logger.info(f"Early stopping at epoch {epoch}")
                break
        
        # Load best model
        self.model.load_state_dict(torch.load('best_risk_aware_model.pth'))
        self.is_trained = True
        
        logger.info(f"Risk-aware training completed. Best validation loss: {best_val_loss:.6f}")
        
        return {
            'best_val_loss': best_val_loss,
            'epochs_trained': len(self.training_history),
            'final_lr': optimizer.param_groups[0]['lr']
        }
    
    def _create_risk_aware_loaders(self, sequences: np.ndarray, price_targets: np.ndarray, 
                                  risk_targets: np.ndarray) -> Tuple[DataLoader, DataLoader]:
        """Create data loaders for risk-aware training"""
        
        class RiskAwareDataset(Dataset):
            def __init__(self, sequences, price_targets, risk_targets):
                self.sequences = torch.FloatTensor(sequences)
                self.price_targets = torch.FloatTensor(price_targets)
                self.risk_targets = torch.FloatTensor(risk_targets)
            
            def __len__(self):
                return len(self.sequences)
            
            def __getitem__(self, idx):
                return self.sequences[idx], self.price_targets[idx], self.risk_targets[idx]
        
        # Split data
        split_idx = int(len(sequences) * (1 - self.config.validation_split))
        
        train_dataset = RiskAwareDataset(
            sequences[:split_idx], 
            price_targets[:split_idx], 
            risk_targets[:split_idx]
        )
        val_dataset = RiskAwareDataset(
            sequences[split_idx:], 
            price_targets[split_idx:], 
            risk_targets[split_idx:]
        )
        
        train_loader = DataLoader(train_dataset, batch_size=self.config.batch_size, shuffle=True)
        val_loader = DataLoader(val_dataset, batch_size=self.config.batch_size, shuffle=False)
        
        return train_loader, val_loader
    
    def predict_with_risk(self, data: pd.DataFrame, steps_ahead: int = 1) -> Tuple[np.ndarray, np.ndarray]:
        """Make predictions with risk estimates"""
        
        if not self.is_trained:
            raise ValueError("Model must be trained before making predictions")
        
        self.model.eval()
        
        # Prepare input data (need to add risk features)
        returns = data.iloc[:, 0].pct_change().fillna(0)  # Assuming first column is price
        
        # Calculate risk features (same as in training)
        volatility = returns.rolling(window=20).std().fillna(0)
        var_5 = returns.rolling(window=20).quantile(0.05).fillna(0)
        
        cumulative = (1 + returns).cumprod()
        running_max = cumulative.expanding().max()
        drawdown = (cumulative - running_max) / running_max
        max_drawdown = drawdown.rolling(window=20).min().fillna(0)
        
        sharpe = returns.rolling(window=20).mean() / returns.rolling(window=20).std()
        sharpe = sharpe.fillna(0)
        
        risk_features = pd.DataFrame({
            'volatility': volatility,
            'var_5': var_5,
            'max_drawdown': max_drawdown,
            'sharpe': sharpe
        })
        
        combined_data = pd.concat([data, risk_features], axis=1)
        scaled_data = self.scaler.transform(combined_data.values)
        
        # Take the last sequence_length points
        input_sequence = scaled_data[-self.config.sequence_length:]
        input_tensor = torch.FloatTensor(input_sequence).unsqueeze(0).to(self.device)
        
        price_predictions = []
        risk_predictions = []
        
        with torch.no_grad():
            for _ in range(steps_ahead):
                price_output, risk_output = self.model(input_tensor)
                
                price_pred = price_output.cpu().numpy()[0, 0]
                risk_pred = risk_output.cpu().numpy()[0, 0]
                
                price_predictions.append(price_pred)
                risk_predictions.append(risk_pred)
                
                # Update input sequence for multi-step prediction
                if steps_ahead > 1:
                    new_point = np.zeros(scaled_data.shape[1])
                    new_point[0] = price_pred  # Price prediction
                    new_point[-4] = risk_pred  # Risk prediction (volatility)
                    
                    new_sequence = np.vstack([input_sequence[1:], new_point])
                    input_sequence = new_sequence
                    input_tensor = torch.FloatTensor(new_sequence).unsqueeze(0).to(self.device)
        
        return np.array(price_predictions), np.array(risk_predictions)


class WaveNetPredictor(BasePredictor):
    """WaveNet-based predictor"""
    
    def _create_model(self, input_size: int, output_size: int) -> nn.Module:
        return WaveNetModel(
            input_size=input_size,
            residual_channels=32,
            dilation_channels=32,
            skip_channels=256,
            output_size=output_size,
            num_blocks=4,
            num_layers=10
        )
    
    def _load_model_architecture(self, model_data: Dict):
        input_size = len(self.scaler.scale_)
        output_size = 1
        
        self.model = self._create_model(input_size, output_size)
        self.model.load_state_dict(model_data['model_state_dict'])
        self.model.to(self.device)


class AttentionLSTMPredictor(BasePredictor):
    """Attention-based LSTM predictor"""
    
    def _create_model(self, input_size: int, output_size: int) -> nn.Module:
        return AttentionLSTM(
            input_size=input_size,
            hidden_size=self.config.hidden_size,
            num_layers=self.config.num_layers,
            output_size=output_size,
            dropout=self.config.dropout
        )
    
    def _load_model_architecture(self, model_data: Dict):
        input_size = len(self.scaler.scale_)
        output_size = 1
        
        self.model = self._create_model(input_size, output_size)
        self.model.load_state_dict(model_data['model_state_dict'])
        self.model.to(self.device)


class CNNLSTMPredictor(BasePredictor):
    """CNN-LSTM hybrid predictor"""
    
    def _create_model(self, input_size: int, output_size: int) -> nn.Module:
        return CNNLSTMModel(
            input_size=input_size,
            cnn_filters=64,
            lstm_hidden=self.config.hidden_size,
            lstm_layers=self.config.num_layers,
            output_size=output_size,
            dropout=self.config.dropout
        )
    
    def _load_model_architecture(self, model_data: Dict):
        input_size = len(self.scaler.scale_)
        output_size = 1
        
        self.model = self._create_model(input_size, output_size)
        self.model.load_state_dict(model_data['model_state_dict'])
        self.model.to(self.device)


class AdvancedEnsemblePredictor:
    """Advanced ensemble with dynamic weighting and risk consideration"""
    
    def __init__(self, config: ModelConfig):
        self.config = config
        self.models = {}
        self.model_performance = {}
        self.dynamic_weights = {}
        self.risk_threshold = 0.02  # 2% daily volatility threshold
        
    def add_model(self, name: str, model: BasePredictor):
        """Add model to ensemble"""
        self.models[name] = model
        self.model_performance[name] = {'accuracy': 0.5, 'risk_score': 0.5}
        self.dynamic_weights[name] = 1.0 / len(self.models)
    
    def train_ensemble(self, data: pd.DataFrame, target_column: str = 'Close') -> Dict[str, Any]:
        """Train all models and evaluate performance"""
        
        results = {}
        
        # Split data for training and validation
        split_idx = int(len(data) * 0.8)
        train_data = data.iloc[:split_idx]
        val_data = data.iloc[split_idx:]
        
        for name, model in self.models.items():
            logger.info(f"Training {name}...")
            
            try:
                # Train model
                train_result = model.train(train_data, target_column)
                
                # Evaluate on validation set
                eval_result = model.evaluate(val_data, target_column)
                
                # Update performance metrics
                self.model_performance[name] = {
                    'accuracy': eval_result.get('directional_accuracy', 0.5),
                    'risk_score': 1.0 - eval_result.get('rmse', 1.0),  # Lower RMSE = higher score
                    'mse': eval_result.get('mse', float('inf'))
                }
                
                results[name] = {
                    'train_result': train_result,
                    'eval_result': eval_result,
                    'performance': self.model_performance[name]
                }
                
                logger.info(f"{name} training completed. Accuracy: {eval_result.get('directional_accuracy', 0):.3f}")
                
            except Exception as e:
                logger.error(f"Failed to train {name}: {e}")
                results[name] = {'error': str(e)}
        
        # Update dynamic weights based on performance
        self._update_dynamic_weights()
        
        return results
    
    def _update_dynamic_weights(self):
        """Update model weights based on performance"""
        
        total_score = 0
        scores = {}
        
        for name, performance in self.model_performance.items():
            # Combine accuracy and risk score
            score = 0.7 * performance['accuracy'] + 0.3 * performance['risk_score']
            scores[name] = score
            total_score += score
        
        # Normalize weights
        if total_score > 0:
            for name in scores:
                self.dynamic_weights[name] = scores[name] / total_score
        else:
            # Equal weights if no valid scores
            equal_weight = 1.0 / len(self.models)
            for name in self.models:
                self.dynamic_weights[name] = equal_weight
    
    def predict_ensemble(self, data: pd.DataFrame, steps_ahead: int = 1,
                        use_risk_weighting: bool = True) -> Dict[str, Any]:
        """Make ensemble predictions with risk-aware weighting"""
        
        predictions = {}
        risk_scores = {}
        
        # Get predictions from all models
        for name, model in self.models.items():
            if not model.is_trained:
                continue
            
            try:
                if isinstance(model, RiskAwarePredictor):
                    price_pred, risk_pred = model.predict_with_risk(data, steps_ahead)
                    predictions[name] = price_pred
                    risk_scores[name] = risk_pred
                else:
                    pred = model.predict(data, steps_ahead)
                    predictions[name] = pred
                    risk_scores[name] = np.full_like(pred, 0.5)  # Default risk score
                    
            except Exception as e:
                logger.error(f"Prediction failed for {name}: {e}")
        
        if not predictions:
            return {'error': 'No valid predictions available'}
        
        # Calculate ensemble prediction
        ensemble_pred = np.zeros_like(list(predictions.values())[0])
        ensemble_risk = np.zeros_like(list(risk_scores.values())[0])
        total_weight = 0
        
        for name, pred in predictions.items():
            weight = self.dynamic_weights.get(name, 0)
            
            # Risk-based weight adjustment
            if use_risk_weighting:
                risk_score = np.mean(risk_scores[name])
                if risk_score > self.risk_threshold:
                    weight *= 0.5  # Reduce weight for high-risk predictions
            
            ensemble_pred += weight * pred
            ensemble_risk += weight * risk_scores[name]
            total_weight += weight
        
        if total_weight > 0:
            ensemble_pred /= total_weight
            ensemble_risk /= total_weight
        
        # Calculate prediction confidence
        pred_std = np.std([pred for pred in predictions.values()], axis=0)
        confidence = 1.0 / (1.0 + pred_std)  # Higher std = lower confidence
        
        return {
            'ensemble_prediction': ensemble_pred,
            'ensemble_risk': ensemble_risk,
            'individual_predictions': predictions,
            'individual_risks': risk_scores,
            'model_weights': self.dynamic_weights.copy(),
            'prediction_confidence': confidence,
            'risk_adjusted': use_risk_weighting
        }
    
    def get_model_rankings(self) -> List[Tuple[str, float]]:
        """Get models ranked by performance"""
        
        rankings = []
        for name, performance in self.model_performance.items():
            score = 0.7 * performance['accuracy'] + 0.3 * performance['risk_score']
            rankings.append((name, score))
        
        return sorted(rankings, key=lambda x: x[1], reverse=True)
    
    def save_ensemble(self, directory: str):
        """Save entire ensemble"""
        import os
        os.makedirs(directory, exist_ok=True)
        
        # Save individual models
        for name, model in self.models.items():
            model_path = os.path.join(directory, f"{name}_model.pth")
            model.save_model(model_path)
        
        # Save ensemble metadata
        ensemble_data = {
            'model_performance': self.model_performance,
            'dynamic_weights': self.dynamic_weights,
            'risk_threshold': self.risk_threshold,
            'config': self.config.__dict__
        }
        
        metadata_path = os.path.join(directory, "ensemble_metadata.json")
        with open(metadata_path, 'w') as f:
            json.dump(ensemble_data, f, indent=2)
        
        logger.info(f"Ensemble saved to {directory}")
    
    def load_ensemble(self, directory: str):
        """Load entire ensemble"""
        import os
        
        # Load ensemble metadata
        metadata_path = os.path.join(directory, "ensemble_metadata.json")
        with open(metadata_path, 'r') as f:
            ensemble_data = json.load(f)
        
        self.model_performance = ensemble_data['model_performance']
        self.dynamic_weights = ensemble_data['dynamic_weights']
        self.risk_threshold = ensemble_data['risk_threshold']
        
        # Load individual models
        for name in self.models:
            model_path = os.path.join(directory, f"{name}_model.pth")
            if os.path.exists(model_path):
                self.models[name].load_model(model_path)
        
        logger.info(f"Ensemble loaded from {directory}")


class MLModelFactory:
    """Factory for creating different ML models"""
    
    @staticmethod
    def create_model(model_type: str, config: ModelConfig, **kwargs) -> BasePredictor:
        """Create ML model based on type"""
        
        model_type = model_type.lower()
        
        if model_type == 'lstm':
            return LSTMPredictor(config)
        elif model_type == 'gru':
            return GRUPredictor(config)
        elif model_type == 'transformer':
            nhead = kwargs.get('nhead', 8)
            return TransformerPredictor(config, nhead)
        elif model_type == 'wavenet':
            return WaveNetPredictor(config)
        elif model_type == 'attention_lstm':
            return AttentionLSTMPredictor(config)
        elif model_type == 'cnn_lstm':
            return CNNLSTMPredictor(config)
        elif model_type == 'risk_aware':
            risk_weight = kwargs.get('risk_weight', 0.1)
            return RiskAwarePredictor(config, risk_weight)
        else:
            raise ValueError(f"Unknown model type: {model_type}")
    
    @staticmethod
    def create_ensemble(config: ModelConfig, model_types: List[str], **kwargs) -> AdvancedEnsemblePredictor:
        """Create ensemble with specified model types"""
        
        ensemble = AdvancedEnsemblePredictor(config)
        
        for model_type in model_types:
            model = MLModelFactory.create_model(model_type, config, **kwargs)
            ensemble.add_model(f"{model_type}_model", model)
        
        return ensemble