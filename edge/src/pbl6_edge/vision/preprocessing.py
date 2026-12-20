import cv2


def prepare(image, gaussian_kernel):
    grayscale = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return grayscale, cv2.GaussianBlur(grayscale, (gaussian_kernel, gaussian_kernel), 0)
