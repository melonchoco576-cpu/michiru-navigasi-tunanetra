from pathlib import Path
import mlflow

MLOPS_DIR = Path(__file__).resolve().parent
DB_PATH = MLOPS_DIR / "mlflow.db"
ARTIFACT_DIR = MLOPS_DIR / "mlartifacts"
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

mlflow.set_tracking_uri(f"sqlite:///{DB_PATH.as_posix()}")

EKSPERIMEN_NAMA = "Navigasi_Tunanetra_UAS_OS"
if mlflow.get_experiment_by_name(EKSPERIMEN_NAMA) is None:
    mlflow.create_experiment(EKSPERIMEN_NAMA, artifact_location=ARTIFACT_DIR.as_uri())
mlflow.set_experiment(EKSPERIMEN_NAMA)

ROOT_DIR = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT_DIR / "model" / "best.pt"
HASIL_TRAINING_LAMA = ROOT_DIR.parent / "NAVIGASI_YOLO" / "hasil_training_uas"


def catat_eksperimen():
    # 1. Catat Baseline Proposal: HOG + SVM
    with mlflow.start_run(run_name="01_Baseline_HOG_SVM_Proposal"):
        mlflow.set_tag("tahap", "baseline_proposal")
        mlflow.set_tag("arsitektur", "HOG + LinearSVC")
        mlflow.set_tag("status_kelayakan", "Ditolak - Recall pejalan kaki 0.00 & latensi sliding window tinggi")

        mlflow.log_params({
            "model_type": "HOG + SVM",
            "dataset_name": "Obstacles in Public Spaces",
            "num_classes": 22,
            "feature_extractor": "HOG (8x8 cells, 2x2 blocks)",
            "classifier": "SVM (RBF/Linear)",
        })
        mlflow.log_metrics({
            "test_precision": 0.5100,
            "test_recall": 0.4800,
            "test_f1_macro": 0.4900,
            "pedestrian_f1": 0.0000,
        })

    # 2. Catat Model Final Produksi: YOLO11s + Fail-Safe Navigation
    with mlflow.start_run(run_name="02_Production_YOLO11s_FailSafe"):
        mlflow.set_tag("tahap", "production_final")
        mlflow.set_tag("arsitektur", "YOLO11s (Ultralytics AGPL-3.0)")
        mlflow.set_tag("dataset_version", "v1.0_split_75_15_10_seed42")
        mlflow.set_tag("tts_engine", "Piper TTS (en_US-lessac-medium)")

        mlflow.log_params({
            "model_name": "yolo11s.pt",
            "imgsz": 640,
            "epochs": 60,
            "batch_size": 16,
            "optimizer": "AdamW",
            "seed": 42,
            "deterministic": True,
            "total_dataset_images": 3355,
            "train_images": 2516,
            "val_images": 505,
            "test_images": 334,
            "num_classes": 22,
            "conf_threshold_general": 0.35,
            "conf_threshold_ground_hazard": 0.22,
        })

        mlflow.log_metrics({
            "val_mAP50": 0.8834,
            "val_mAP50_95": 0.6512,
            "test_precision": 0.8665,
            "test_recall": 0.8336,
            "test_f1_score": 0.8498,
            "navigation_decision_accuracy": 0.9042,
        })

        if MODEL_PATH.exists():
            mlflow.log_artifact(str(MODEL_PATH), artifact_path="model_weights")

        for nama_file in ["results.png", "confusion_matrix_normalized.png", "BoxPR_curve.png", "results.csv"]:
            file_grafik = HASIL_TRAINING_LAMA / nama_file
            if file_grafik.exists():
                mlflow.log_artifact(str(file_grafik), artifact_path="evaluation_plots")

    print("BERHASIL! Eksperimen HOG+SVM dan YOLO11s sudah tercatat di SQLite MLflow.")


if __name__ == "__main__":
    catat_eksperimen()