import pandas as pd
import torch
import os

from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, precision_score, recall_score
from torch import nn

from transformers import DebertaV2TokenizerFast, DebertaV2ForSequenceClassification, Trainer, TrainingArguments

from sklearn.utils.class_weight import compute_class_weight
import numpy as np

import matplotlib.pyplot as plt

model_name = 'microsoft/deberta-v3-base'

# Load data
print("Preparing dataframes...")
manual_training_data_path = r"E:\HonorsResearchData\annotations\journals_manual.csv"
synthetic_training_data_path = r"E:\HonorsResearchData\annotations\synthetic\1_class"

manual_df = pd.read_csv(manual_training_data_path, index_col=0)
synthetic_dfs = []
for root, _, files in os.walk(synthetic_training_data_path):
    for file_name in files:
        file_path = os.path.join(root, file_name)
        synthetic_dfs.append(pd.read_csv(file_path, index_col=0))

# combine synthetic and manual annotations
df = pd.concat([manual_df] + synthetic_dfs, ignore_index=True, sort=False)
df.reset_index(drop=True, inplace=True)

# Separate out real data to only be used for validation
# full_synthetic_df = pd.concat(synthetic_dfs)
# full_synthetic_df.reset_index(drop=True, inplace=True)
#
# train_texts = full_synthetic_df['raw_text']
# train_labels = full_synthetic_df['backend_features']
# val_texts = manual_df['raw_text']
# val_labels = manual_df['backend_features']

texts = df['raw_text']  # Replace with your text column name
# labels = df['backend_features']
labels = df[["backend_features", "api_databases", "bug_fix", "testing", "code_review", "ux_ui_frontend"]].values

# Split the data
train_texts, val_texts, train_labels, val_labels = train_test_split(
    texts, labels, test_size=0.2, random_state=42
)

# Initialize the BERT tokenizer
tokenizer = DebertaV2TokenizerFast.from_pretrained(model_name)

# Tokenize the text
train_encodings = tokenizer(list(train_texts), truncation=True, padding=True, max_length=128, return_tensors="pt")
val_encodings = tokenizer(list(val_texts), truncation=True, padding=True, max_length=128, return_tensors="pt")


class TextDataset(torch.utils.data.Dataset):
    def __init__(self, encodings, labels):
        self.encodings = encodings
        self.labels = labels

    def __len__(self):
        return len(self.labels)

    def __getitem__(self, idx):
        item = {key: val[idx].detach().clone() for key, val in self.encodings.items()}
        item['labels'] = torch.tensor(self.labels[idx])
        return item


train_dataset = TextDataset(train_encodings, list(train_labels))
val_dataset = TextDataset(val_encodings, list(val_labels))

model = DebertaV2ForSequenceClassification.from_pretrained(model_name, num_labels=6)


class CustomTrainer(Trainer):
    def compute_loss(self, model, inputs, return_outputs=False, num_items_in_batch=None):
        """Custom loss computation with automatic class weighting."""

        labels = inputs.pop("labels") if "labels" in inputs else None
        outputs = model(**inputs)

        if labels is not None:
            logits = outputs.logits
            device = logits.device

            # Convert labels to numpy for class weight computation
            labels_np = labels.cpu().numpy()

            # Compute class weights for each label independently
            num_classes = labels_np.shape[1]  # Assumes labels are in shape (batch_size, num_classes)
            class_weights = np.zeros(num_classes)

            for i in range(num_classes):
                unique_classes = np.unique(labels_np[:, i])  # Ensure classes exist
                if len(unique_classes) > 1:  # Avoid errors when a class has only one value
                    class_weights[i] = compute_class_weight(
                        class_weight="balanced",
                        classes=unique_classes,
                        y=labels_np[:, i]
                    )[1]  # Get weight for the positive class (assuming binary labels)
                else:
                    class_weights[i] = 1.0  # Default weight when no variation exists

            # Convert class weights to tensor
            class_weights_tensor = torch.tensor(class_weights, dtype=torch.float32).to(device)

            # Apply weighted BCE loss for multi-label classification
            loss_fct = torch.nn.BCEWithLogitsLoss(weight=class_weights_tensor)
            loss = loss_fct(logits, labels.float())

        else:
            loss = outputs["loss"] if isinstance(outputs, dict) else outputs[0]

        return (loss, outputs) if return_outputs else loss


def compute_metrics(eval_pred):
    logits, labels = eval_pred
    predictions = (logits > 0).astype(int)  # Convert logits to binary predictions (threshold at 0)

    accuracy = accuracy_score(labels, predictions)
    precision = precision_score(labels, predictions, average="macro", zero_division=1)  # "macro" handles multi-label
    recall = recall_score(labels, predictions, average="macro", zero_division=1)

    return {"accuracy": accuracy, "precision": precision, "recall": recall}


if __name__ == '__main__':
    training_args = TrainingArguments(
        output_dir='./results',
        num_train_epochs=30,
        per_device_train_batch_size=16,
        per_device_eval_batch_size=16,
        warmup_steps=500,
        weight_decay=0.01,
        logging_dir='./logs',
        logging_steps=10,
        eval_strategy="epoch"
    )

    trainer = CustomTrainer(
        model=model,
        args=training_args,
        train_dataset=train_dataset,
        eval_dataset=val_dataset,
        compute_metrics=compute_metrics
    )

    # Train the model
    trainer.train()

    print("Training done")

    predictions = trainer.predict(val_dataset)

    predicted_labels = np.argmax(predictions.predictions, axis=1)

    # Convert one-hot encoded labels to class indices
    true_labels = np.argmax(predictions.label_ids, axis=1)

    # Find misclassified indices
    misclassified_indices = np.where(predicted_labels != true_labels)[0]

    misclassified_examples = [val_dataset[i] for i in misclassified_indices]
    texts = list(val_texts)
    for idx in misclassified_indices:
        print(f"Example {idx} with length {len(texts[int(idx)].split())}: True Label = {true_labels[idx]}, Predicted Label = {predicted_labels[idx]}")


