"""LSTM dự báo PM2.5 (Keras). CHƯA chạy thử trong phiên soạn tài liệu (không có TensorFlow). Nhóm cần cài và huấn luyện trên dữ liệu thực."""
def build_lstm(look_back: int, n_features: int, units: int = 64, dropout: float = 0.2, lr: float = 1e-3):
    from tensorflow import keras
    from tensorflow.keras import layers
    model = keras.Sequential([
        layers.Input(shape=(look_back, n_features)),
        layers.LSTM(units, return_sequences=True), layers.Dropout(dropout),
        layers.LSTM(units // 2), layers.Dropout(dropout), layers.Dense(1)])
    model.compile(optimizer=keras.optimizers.Adam(lr), loss="mse", metrics=["mae"])
    return model

def fit(model, X_tr, y_tr, X_val, y_val, epochs=100, batch_size=64):
    from tensorflow import keras
    cb = [keras.callbacks.EarlyStopping(patience=10, restore_best_weights=True),
          keras.callbacks.ReduceLROnPlateau(patience=4, factor=0.5)]
    return model.fit(X_tr, y_tr, validation_data=(X_val, y_val), epochs=epochs,
                     batch_size=batch_size, shuffle=False, callbacks=cb, verbose=2)
