"""Install the LandmarkersAI Vertex trainer package."""

from setuptools import find_packages, setup


setup(
    name="landmarkers-trainer",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "catboost>=1.2.10",
        "pandas>=2.3.3",
        "scikit-learn>=1.7,<2",
        "scipy>=1.18.1",
        "wandb>=0.31.0",
    ],
    description="LandmarkersAI review-pathway trainer task",
)
