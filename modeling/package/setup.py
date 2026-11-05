"""Install the LandmarkersAI Vertex trainer package."""

from setuptools import find_packages, setup


setup(
    name="landmarkers-trainer",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "catboost==1.2.10",
        "google-cloud-secret-manager==2.25.0",
        "google-cloud-storage==3.17.1",
        # Vertex's Python 3.10 training runtime cannot install the latest
        # Python 3.11+/3.12-only releases.
        "numpy==2.2.6",
        "pandas==2.2.3",
        "scikit-learn==1.6.1",
        "scipy==1.15.3",
        "wandb==0.31.0",
    ],
    include_package_data=True,
    package_data={
        "modeling": ["*.json"],
        "data.normalization": ["*.json"],
        "data.normalization.worktypes": ["*.json"],
        "data.preparation": ["*.json"],
        "artifacts.feature_selection": ["*.csv"],
    },
    description="LandmarkersAI review-pathway trainer task",
)
