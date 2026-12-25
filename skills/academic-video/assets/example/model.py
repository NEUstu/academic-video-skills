"""Independent worked example. The video pipeline only indexes this file."""


def mae(observations, predictions):
    if not observations or len(observations) != len(predictions):
        raise ValueError("Need paired data")
    return sum(abs(y-p) for y, p in zip(observations, predictions)) / len(observations)


if __name__ == "__main__":
    obs = [8, 10, 13, 9]
    for method, pred in [("参照方法", [10]*4), ("候选方法", [9, 9, 12, 8])]:
        print(method, mae(obs, pred))
