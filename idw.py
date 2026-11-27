"""IDW and wind-weighted IDW, implemented directly in numpy (no interpolation library)."""
import numpy as np

def idw(st_xy, vals, tgt_xy, p=2.0, wind_to=None, alpha=0.0, eps=0.1):
    """
    st_xy  (N,2) station coords in km     vals (N,) station values (no NaN)
    tgt_xy (M,2) target coords in km
    Plain IDW:   w_i = 1 / d_i^p
    Wind-weighted: w_i' = w_i * max(eps, 1 + alpha*cos(theta_i))
       theta_i = angle between wind-travel direction and the vector station_i -> target.
       cos = +1 : target is directly downwind of station i (weight boosted)
       cos = -1 : target is directly upwind (weight reduced; eps keeps weights positive)
    """
    d = tgt_xy[:, None, :] - st_xy[None, :, :]            # (M,N,2) station -> target
    dist = np.maximum(np.linalg.norm(d, axis=2), 1e-3)     # avoid divide by zero at a station
    w = 1.0 / dist ** p
    if wind_to is not None and alpha != 0.0:
        cos = (d @ wind_to) / dist
        w = w * np.maximum(eps, 1.0 + alpha * cos)
    return (w * vals[None, :]).sum(axis=1) / w.sum(axis=1)
