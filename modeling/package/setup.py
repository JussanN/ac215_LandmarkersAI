"""Install the LandmarkersAI Vertex trainer package."""

from setuptools import find_packages, setup


setup(
    name="landmarkers-trainer",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "catboost==1.2.10",
        "google-cloud-storage==3.17.1",
        "numpy==2.5.3",
        "pandas==3.0.6",
        "scikit-learn==1.9.1",
        "scipy==1.18.1",
        "wandb==0.31.0",
    ],
    include_package_data=True,
    package_data={
        "modeling": ["*.json"],
        "data.normalization": ["*.json"],
        "data.normalization.worktypes": ["*.json"],
        "data.preparation": ["*.json"],
    },
    description="LandmarkersAI review-pathway trainer task",
)
