# ---------- Ubuntu 24.04 + ROS 2 Jazzy desktop ----------
FROM osrf/ros:jazzy-desktop
ENV DEBIAN_FRONTEND=noninteractive
SHELL ["/bin/bash", "-c"]

# ---------- Webots R2025a ----------
ARG WEBOTS_VERSION=R2025a
RUN apt-get update \
 && apt-get install -y --no-install-recommends wget ca-certificates \
 && wget -q https://github.com/cyberbotics/webots/releases/download/${WEBOTS_VERSION}/webots_2025a_amd64.deb -O /tmp/webots.deb \
 && apt-get install -y --no-install-recommends /tmp/webots.deb \
 && rm /tmp/webots.deb && rm -rf /var/lib/apt/lists/*
ENV WEBOTS_HOME=/usr/local/webots

# ---------- ROS-пакеты ----------
RUN apt-get update && apt-get install -y --no-install-recommends \
      ros-jazzy-navigation2 \
      ros-jazzy-nav2-bringup \
      ros-jazzy-webots-ros2 \
      python3-colcon-common-extensions \
 && rm -rf /var/lib/apt/lists/*

# ---------- Python ----------
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3-numpy \
    python3-scipy \
    python3-matplotlib \
    python3-pytest \
    mesa-utils \
 && rm -rf /var/lib/apt/lists/*

# ---------- User ----------
ARG UID=1000
ARG GID=1000
RUN groupmod -g ${GID} ubuntu && usermod -u ${UID} -g ${GID} ubuntu
USER ubuntu
ENV USER=ubuntu
WORKDIR /home/ubuntu
RUN mkdir -p ~/.cache ~/.config \
 && echo "source /opt/ros/jazzy/setup.bash" >> ~/.bashrc
